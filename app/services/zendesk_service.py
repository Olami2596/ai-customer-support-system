import sqlite3
import time
import httpx
import threading
from pathlib import Path
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from app.core.config import settings


class TicketIdempotencyStore:
    """
    Local durable ledger preventing repeated ticket submissions.

    Phase 4 can associate these records with persistent Airtable
    conversation records without removing this protection.
    """

    def __init__(self, db_path="data/ticket_idempotency.sqlite3"):
        self.db_path = str(db_path)

        Path(self.db_path).parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        with sqlite3.connect(self.db_path) as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS ticket_requests (
                    idempotency_key TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    ticket_id INTEGER,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

    def reserve(self, key: str) -> tuple[str, int | None]:
        with sqlite3.connect(self.db_path, timeout=10) as connection:
            connection.execute("BEGIN IMMEDIATE")

            row = connection.execute(
                """
                SELECT
                    status,
                    ticket_id,
                    strftime('%s', 'now') - strftime('%s', updated_at)
                FROM ticket_requests
                WHERE idempotency_key = ?
                """,
                (key,),
            ).fetchone()

            if row:
                status, ticket_id, age_seconds = row

                if status == "created":
                    connection.commit()
                    return status, ticket_id

                if status == "pending" and age_seconds < 300:
                    connection.commit()
                    return status, ticket_id

                # Failed or stale pending request: allow recovery.
                connection.execute(
                    """
                    UPDATE ticket_requests
                    SET status = 'pending',
                        updated_at = CURRENT_TIMESTAMP
                    WHERE idempotency_key = ?
                    """,
                    (key,),
                )
            else:
                connection.execute(
                    """
                    INSERT INTO ticket_requests (
                        idempotency_key,
                        status
                    )
                    VALUES (?, 'pending')
                    """,
                    (key,),
                )

            connection.commit()
            return "reserved", None

    def mark_created(self, key: str, ticket_id: int):
        with sqlite3.connect(self.db_path, timeout=10) as connection:
            connection.execute(
                """
                UPDATE ticket_requests
                SET status = 'created',
                    ticket_id = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE idempotency_key = ?
                """,
                (ticket_id, key),
            )

    def mark_failed(self, key: str):
        with sqlite3.connect(self.db_path, timeout=10) as connection:
            connection.execute(
                """
                UPDATE ticket_requests
                SET status = 'failed',
                    updated_at = CURRENT_TIMESTAMP
                WHERE idempotency_key = ?
                """,
                (key,),
            )


class ZendeskService:
    """
    Zendesk integration using OAuth 2.0 Client Credentials.

    Access tokens are cached in memory and renewed automatically.
    """

    def __init__(self, client=None, store=None):
        self.client = (
            client
            if client is not None
            else httpx.Client(timeout=settings.zendesk_timeout_seconds)
        )

        self.store = store if store is not None else TicketIdempotencyStore()

        self._access_token: str | None = None
        self._token_expires_at: float = 0
        self._token_lock = threading.Lock()

    @property
    def configured(self) -> bool:
        return bool(
            settings.zendesk_subdomain
            and settings.zendesk_client_id
            and settings.zendesk_client_secret
        )

    @property
    def base_url(self) -> str:
        return f"https://{settings.zendesk_subdomain}.zendesk.com" "/api/v2"

    @property
    def oauth_url(self) -> str:
        return f"https://{settings.zendesk_subdomain}.zendesk.com" "/oauth/tokens"

    def _get_access_token(self, force_refresh: bool = False) -> str:
        """
        Obtain an OAuth access token or reuse a valid cached token.

        Zendesk Client Credentials does not require a refresh token.
        A new access token is requested using the client credentials.
        """

        with self._token_lock:
            if force_refresh:
                self._access_token = None
                self._token_expires_at = 0

            if self._access_token and time.monotonic() < self._token_expires_at:
                return self._access_token

            response = self.client.post(
                self.oauth_url,
                data={
                    "grant_type": "client_credentials",
                    "client_id": settings.zendesk_client_id,
                    "client_secret": settings.zendesk_client_secret,
                    "scope": settings.zendesk_oauth_scope,
                },
                headers={
                    "Accept": "application/json",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
            )

            response.raise_for_status()

            token_data = response.json()
            access_token = token_data.get("access_token")
            expires_in = int(token_data.get("expires_in", 1800))

            if not access_token:
                raise RuntimeError(
                    "Zendesk OAuth response did not contain an access token."
                )

            # Refresh before the actual expiry to allow for request delays.
            safety_buffer = min(60, expires_in * 0.1)

            self._access_token = access_token
            self._token_expires_at = time.monotonic() + max(
                1, expires_in - safety_buffer
            )

            return self._access_token

    def _invalidate_access_token(self):
        with self._token_lock:
            self._access_token = None
            self._token_expires_at = 0

    def _api_request(self, method: str, url: str, **kwargs):
        """
        Make an authenticated Zendesk API request.

        If Zendesk rejects the token with HTTP 401, obtain a new token
        and retry the request once.
        """

        token = self._get_access_token()

        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

        headers.update(kwargs.pop("headers", {}))
        headers["Authorization"] = f"Bearer {token}"

        response = self.client.request(
            method,
            url,
            headers=headers,
            **kwargs,
        )

        if response.status_code == 401:
            self._invalidate_access_token()

            new_token = self._get_access_token()

            headers["Authorization"] = f"Bearer {new_token}"

            response = self.client.request(
                method,
                url,
                headers=headers,
                **kwargs,
            )

        return response

    def _find_existing_ticket(self, key: str) -> int | None:
        response = self._api_request(
            "GET",
            f"{self.base_url}/tickets.json",
            params={"external_id": key},
        )

        response.raise_for_status()

        tickets = response.json().get("tickets", [])

        if tickets:
            return int(tickets[0]["id"])

        return None

    def create_escalation_ticket(
        self,
        *,
        idempotency_key: str,
        customer_message: str,
        intent: str,
        confidence: float,
        escalation_reasons: list[str],
        sources: list[dict],
        customer_email: str | None = None,
        customer_name: str | None = None,
    ) -> dict:

        if not self.configured:
            return {
                "status": "not_configured",
                "ticket_id": None,
            }

        reservation, existing_id = self.store.reserve(idempotency_key)

        if reservation == "created":
            return {
                "status": "already_exists",
                "ticket_id": existing_id,
            }

        if reservation == "pending":
            return {
                "status": "pending",
                "ticket_id": existing_id,
            }

        try:
            # Recover a ticket created before a previous process
            # failed to save its ticket ID locally.
            existing_ticket_id = self._find_existing_ticket(idempotency_key)

            if existing_ticket_id is not None:
                self.store.mark_created(
                    idempotency_key,
                    existing_ticket_id,
                )

                return {
                    "status": "already_exists",
                    "ticket_id": existing_ticket_id,
                }

            source_summary = "\n".join(
                f"- {source.get('source_filename')} / " f"{source.get('section_title')}"
                for source in sources
            )

            internal_note = f"""
AI SUPPORT ESCALATION

Intent: {intent}
Confidence: {confidence}
Escalation reasons: {", ".join(escalation_reasons)}

Customer message:
{customer_message}

Retrieved knowledge sources:
{source_summary or "No relevant sources retrieved."}
"""

            ticket = {
                "subject": f"NexaFlow AI escalation: {intent}",
                "comment": {
                    "body": internal_note,
                    "public": False,
                },
                "external_id": idempotency_key,
                "priority": (
                    "high" if "customer_frustrated" in escalation_reasons else "normal"
                ),
                "tags": [
                    "ai_escalation",
                    f"intent_{intent}",
                ],
            }

            if customer_email:
                requester = {"email": customer_email}

                if customer_name:
                    requester["name"] = customer_name

                ticket["requester"] = requester

            payload = {"ticket": ticket}

            response = None

            for attempt in range(settings.zendesk_max_retries + 1):
                try:
                    response = self._api_request(
                        "POST",
                        f"{self.base_url}/tickets.json",
                        json=payload,
                    )

                    # Rate limited: respect Retry-After.
                    if response.status_code == 429:
                        if attempt < settings.zendesk_max_retries:
                            time.sleep(
                                self._get_retry_delay(response, attempt)
                            )
                            continue

                        response.raise_for_status()

                    # Server errors can be ambiguous:
                    # Zendesk might have created the ticket before
                    # returning an error.
                    if response.status_code >= 500:
                        recovered_id = self._find_existing_ticket(
                            idempotency_key
                        )

                        if recovered_id is not None:
                            self.store.mark_created(
                                idempotency_key,
                                recovered_id,
                            )

                            return {
                                "status": "already_exists",
                                "ticket_id": recovered_id,
                            }

                        if attempt < settings.zendesk_max_retries:
                            time.sleep(
                                self._get_retry_delay(response, attempt)
                            )
                            continue

                        response.raise_for_status()

                    response.raise_for_status()
                    break

                except (httpx.TimeoutException, httpx.NetworkError):
                    # The request may have reached Zendesk even though
                    # our application never received its response.
                    recovered_id = self._find_existing_ticket(
                        idempotency_key
                    )

                    if recovered_id is not None:
                        self.store.mark_created(
                            idempotency_key,
                            recovered_id,
                        )

                        return {
                            "status": "already_exists",
                            "ticket_id": recovered_id,
                        }

                    if attempt >= settings.zendesk_max_retries:
                        raise

                    time.sleep(min(2**attempt, 8))

            if response is None:
                raise RuntimeError("Zendesk returned no response.")

            ticket_data = response.json().get("ticket", {})
            ticket_id = int(ticket_data["id"])

            self.store.mark_created(
                idempotency_key,
                ticket_id,
            )

            return {
                "status": "created",
                "ticket_id": ticket_id,
            }

        except Exception:
            self.store.mark_failed(idempotency_key)
            raise

    
    @staticmethod
    def _get_retry_delay(response, attempt: int) -> float:
        """
        Respect Zendesk's Retry-After header.

        Supports both numeric seconds and HTTP-date formats.
        Falls back to exponential backoff.
        """
        retry_after = response.headers.get("Retry-After")

        if retry_after:
            try:
                return max(0.0, float(retry_after))
            except (ValueError, TypeError):
                try:
                    retry_at = parsedate_to_datetime(retry_after)

                    if retry_at.tzinfo is None:
                        retry_at = retry_at.replace(tzinfo=timezone.utc)

                    return max(
                        0.0,
                        (retry_at - datetime.now(timezone.utc)).total_seconds(),
                    )
                except (ValueError, TypeError, OverflowError):
                    pass

        return min(2**attempt, 8)


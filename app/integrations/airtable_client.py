import logging
import time
from urllib.parse import quote

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


class AirtableError(Exception):
    """Raised when an Airtable operation fails."""


class AirtableClient:

    def __init__(self, client=None):
        self.client = client or httpx.Client(timeout=settings.airtable_timeout_seconds)

        self.api_key = settings.airtable_api_key
        self.base_id = settings.airtable_base_id

    @property
    def configured(self) -> bool:
        return bool(self.api_key and self.base_id)

    def _table_url(self, table: str) -> str:
        return f"https://api.airtable.com/v0/" f"{self.base_id}/{quote(table, safe='')}"

    def _headers(self) -> dict:
        if not self.configured:
            raise AirtableError("Airtable credentials are not configured.")

        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def _request(
        self,
        method: str,
        url: str,
        *,
        retry_safe: bool = False,
        **kwargs,
    ) -> dict:

        attempts = settings.airtable_max_retries + 1

        for attempt in range(attempts):
            try:
                response = self.client.request(
                    method,
                    url,
                    headers=self._headers(),
                    **kwargs,
                )

                if response.status_code == 429 or response.status_code >= 500:
                    if retry_safe and attempt < attempts - 1:
                        retry_after = response.headers.get("Retry-After")

                        try:
                            delay = (
                                float(retry_after)
                                if retry_after
                                else min(2**attempt, 8)
                            )
                        except ValueError:
                            delay = min(2**attempt, 8)

                        time.sleep(delay)
                        continue

                response.raise_for_status()

                if not response.content:
                    return {}

                return response.json()

            except (httpx.TimeoutException, httpx.NetworkError) as exc:
                if retry_safe and attempt < attempts - 1:
                    time.sleep(min(2**attempt, 8))
                    continue

                raise AirtableError(
                    f"Airtable network request failed: {type(exc).__name__}"
                ) from exc

            except httpx.HTTPStatusError as exc:
                logger.error(
                    "Airtable HTTP error: status=%s",
                    exc.response.status_code,
                )

                raise AirtableError(
                    f"Airtable returned HTTP {exc.response.status_code}."
                ) from exc

        raise AirtableError("Airtable request failed after retries.")

    def create_record(
        self,
        table: str,
        fields: dict,
    ) -> dict:

        result = self._request(
            "POST",
            self._table_url(table),
            json={"fields": fields},
            retry_safe=False,
        )

        if not result.get("id"):
            raise AirtableError("Airtable did not return a created record.")

        return result

    def list_records(
        self,
        table: str,
        *,
        formula: str | None = None,
        max_records: int = 100,
        sort_field: str | None = None,
        sort_direction: str = "asc",
    ) -> list[dict]:

        params = {"pageSize": min(max_records, 100)}

        if formula:
            params["filterByFormula"] = formula

        if sort_field:
            params["sort[0][field]"] = sort_field
            params["sort[0][direction]"] = sort_direction

        records = []
        offset = None

        while True:
            if offset:
                params["offset"] = offset

            result = self._request(
                "GET",
                self._table_url(table),
                params=params,
                retry_safe=True,
            )

            records.extend(result.get("records", []))

            offset = result.get("offset")

            if not offset or len(records) >= max_records:
                break

        return records[:max_records]

    def update_record(
        self,
        table: str,
        record_id: str,
        fields: dict,
    ) -> dict:

        result = self._request(
            "PATCH",
            f"{self._table_url(table)}/{record_id}",
            json={"fields": fields},
            retry_safe=True,
        )

        return result

"""Safe in-process adapters for portfolio demonstrations.

These adapters never make network requests. Their state is process-local and is
reset when the application restarts; they are not substitutes for production
Zendesk or email delivery.
"""

from __future__ import annotations

import threading
from copy import deepcopy
from datetime import datetime, timezone


class DemoZendeskClient:
    """Simulate Zendesk escalation tickets with in-memory idempotency."""

    def __init__(self, first_ticket_id: int = 900000):
        self._next_ticket_id = first_ticket_id
        self._tickets_by_key: dict[str, dict] = {}
        self._lock = threading.RLock()

    @property
    def configured(self) -> bool:
        return True

    @property
    def tickets(self) -> list[dict]:
        with self._lock:
            return deepcopy(list(self._tickets_by_key.values()))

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
        with self._lock:
            existing = self._tickets_by_key.get(idempotency_key)
            if existing:
                return {"status": "already_exists", "ticket_id": existing["ticket_id"]}

            ticket_id = self._next_ticket_id
            self._next_ticket_id += 1
            ticket = {
                "ticket_id": ticket_id,
                "idempotency_key": idempotency_key,
                "subject": f"NexaFlow demo escalation: {intent}",
                "customer_message": customer_message,
                "intent": intent,
                "confidence": confidence,
                "escalation_reasons": list(escalation_reasons),
                "sources": deepcopy(sources),
                "customer_email": customer_email,
                "customer_name": customer_name,
                "status": "open",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "simulated": True,
            }
            self._tickets_by_key[idempotency_key] = ticket
            return {"status": "created", "ticket_id": ticket_id}


class DemoResendClient:
    """Capture outbound messages locally instead of contacting Resend."""

    def __init__(self):
        self._messages: list[dict] = []
        self._lock = threading.RLock()

    @property
    def configured(self) -> bool:
        return True

    @property
    def outbox(self) -> list[dict]:
        with self._lock:
            return deepcopy(self._messages)

    def send_email(self, *, recipient: str, subject: str, html: str) -> dict:
        with self._lock:
            email_id = f"demo-email-{len(self._messages) + 1:06d}"
            self._messages.append(
                {
                    "id": email_id,
                    "recipient": recipient,
                    "subject": subject,
                    "html": html,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "simulated": True,
                }
            )
            return {"id": email_id, "simulated": True}

# Shared per-process instances ensure separate service objects (for example,
# the public CSAT route and agent route) see the same simulated outbox.
_demo_zendesk = DemoZendeskClient()
_demo_resend = DemoResendClient()


def get_demo_zendesk_client() -> DemoZendeskClient:
    return _demo_zendesk


def get_demo_resend_client() -> DemoResendClient:
    return _demo_resend

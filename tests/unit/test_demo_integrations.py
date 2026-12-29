from datetime import date
from types import SimpleNamespace

from app.core.config import settings
from app.integrations.demo_clients import DemoResendClient, DemoZendeskClient
from app.services.report_email_service import ReportEmailService


def test_demo_zendesk_creates_ticket_without_external_service():
    client = DemoZendeskClient()
    args = {
        "idempotency_key": "demo-request-1",
        "customer_message": "My workflow keeps failing.",
        "intent": "technical_issue",
        "confidence": 0.31,
        "escalation_reasons": ["low_confidence"],
        "sources": [],
        "customer_email": "customer@example.com",
        "customer_name": "Demo Customer",
    }

    first = client.create_escalation_ticket(**args)
    second = client.create_escalation_ticket(**args)

    assert first == {"status": "created", "ticket_id": 900000}
    assert second == {"status": "already_exists", "ticket_id": 900000}
    assert len(client.tickets) == 1
    assert client.tickets[0]["simulated"] is True


def test_demo_resend_captures_email_without_network_call():
    client = DemoResendClient()

    result = client.send_email(
        recipient="customer@example.com",
        subject="Demo CSAT survey",
        html="<p>Thank you.</p>",
    )

    assert result["simulated"] is True
    assert result["id"].startswith("demo-email-")
    assert client.outbox[0]["recipient"] == "customer@example.com"
    assert client.outbox[0]["simulated"] is True


def test_report_email_demo_mode_bypasses_real_recipient_allowlist(monkeypatch):
    monkeypatch.setattr(settings, "demo_mode", True)
    monkeypatch.setattr(settings, "email_mode", "development")
    monkeypatch.setattr(settings, "report_recipient_email", "admin@example.com")
    monkeypatch.setattr(settings, "resend_test_email", "different@example.com")

    class ReportService:
        def generate_report(self):
            return SimpleNamespace(
                period_start=date(2026, 12, 21),
                period_end=date(2026, 12, 27),
                markdown_report="# Demo report",
            )

    resend = DemoResendClient()
    service = ReportEmailService(report_service=ReportService(), resend=resend)

    result = service.generate_and_send()

    assert result["status"] == "sent"
    assert result["email_id"].startswith("demo-email-")
    assert len(resend.outbox) == 1
    assert resend.outbox[0]["recipient"] == "admin@example.com"

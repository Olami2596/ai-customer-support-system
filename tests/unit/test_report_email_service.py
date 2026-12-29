from datetime import date
from types import SimpleNamespace

import pytest

from app.core.config import settings
from app.integrations.resend_client import ResendError
from app.services.report_email_service import (
    ReportEmailError,
    ReportEmailService,
)
from app.services.weekly_report_service import WeeklyReportError


class FakeReportService:

    def __init__(self, report=None, error=None):
        self.report = report
        self.error = error
        self.called = False

    def generate_report(self):
        self.called = True

        if self.error:
            raise self.error

        return self.report


class FakeResend:

    configured = True

    def __init__(self, result=None, error=None):
        self.result = result or {"id": "email_test_123"}
        self.error = error
        self.sent = []

    def send_email(self, **kwargs):
        self.sent.append(kwargs)

        if self.error:
            raise self.error

        return self.result


@pytest.fixture
def report():
    return SimpleNamespace(
        period_start=date(2026, 12, 28),
        period_end=date(2027, 1, 3),
        markdown_report=(
            "# Weekly Customer Support Performance Report\n\n"
            "## Support Performance\n\n"
            "| Metric | Value |\n"
            "|---|---:|\n"
            "| Conversations | 20 |\n"
        ),
    )


@pytest.fixture
def production_email_settings(monkeypatch):

    monkeypatch.setattr(settings, "email_mode", "production")
    monkeypatch.setattr(
        settings,
        "report_recipient_email",
        "admin@example.com",
    )


def test_successful_report_email(
    report,
    production_email_settings,
):

    report_service = FakeReportService(report=report)
    resend = FakeResend()

    service = ReportEmailService(
        report_service=report_service,
        resend=resend,
    )

    result = service.generate_and_send()

    assert result["status"] == "sent"
    assert result["email_id"] == "email_test_123"

    assert report_service.called is True
    assert len(resend.sent) == 1

    email = resend.sent[0]

    assert email["recipient"] == "admin@example.com"
    assert "2026-12-28" in email["subject"]
    assert "2027-01-03" in email["subject"]

    assert "Weekly Customer Support Performance Report" in email["html"]
    assert "<table>" in email["html"]


def test_development_mode_skips_wrong_recipient(
    monkeypatch,
    report,
):

    monkeypatch.setattr(settings, "email_mode", "development")
    monkeypatch.setattr(
        settings,
        "report_recipient_email",
        "admin@example.com",
    )
    monkeypatch.setattr(
        settings,
        "resend_test_email",
        "test@example.com",
    )
    monkeypatch.setattr(settings, "demo_mode", False)

    report_service = FakeReportService(report=report)
    resend = FakeResend()

    service = ReportEmailService(
        report_service=report_service,
        resend=resend,
    )

    result = service.generate_and_send()

    assert result["status"] == "skipped"
    assert report_service.called is False
    assert resend.sent == []


def test_development_mode_allows_test_recipient(
    monkeypatch,
    report,
):

    monkeypatch.setattr(settings, "email_mode", "development")
    monkeypatch.setattr(
        settings,
        "report_recipient_email",
        "test@example.com",
    )
    monkeypatch.setattr(
        settings,
        "resend_test_email",
        "test@example.com",
    )

    report_service = FakeReportService(report=report)
    resend = FakeResend()

    service = ReportEmailService(
        report_service=report_service,
        resend=resend,
    )

    result = service.generate_and_send()

    assert result["status"] == "sent"
    assert len(resend.sent) == 1


def test_missing_recipient_raises_error(monkeypatch):

    monkeypatch.setattr(
        settings,
        "report_recipient_email",
        None,
    )

    service = ReportEmailService(
        report_service=FakeReportService(),
        resend=FakeResend(),
    )

    with pytest.raises(ReportEmailError):
        service.generate_and_send()


def test_resend_definite_failure(
    report,
    production_email_settings,
):

    resend = FakeResend(
        error=ResendError(
            "Resend rejected the request.",
            delivery_uncertain=False,
        )
    )

    service = ReportEmailService(
        report_service=FakeReportService(report=report),
        resend=resend,
    )

    with pytest.raises(ReportEmailError) as exc:

        service.generate_and_send()

    assert exc.value.delivery_uncertain is False


def test_resend_uncertain_failure(
    report,
    production_email_settings,
):

    resend = FakeResend(
        error=ResendError(
            "Delivery outcome uncertain.",
            delivery_uncertain=True,
        )
    )

    service = ReportEmailService(
        report_service=FakeReportService(report=report),
        resend=resend,
    )

    with pytest.raises(ReportEmailError) as exc:

        service.generate_and_send()

    assert exc.value.delivery_uncertain is True


def test_unexpected_email_failure_is_uncertain(
    report,
    production_email_settings,
):

    resend = FakeResend(error=RuntimeError("Unexpected network failure."))

    service = ReportEmailService(
        report_service=FakeReportService(report=report),
        resend=resend,
    )

    with pytest.raises(ReportEmailError) as exc:

        service.generate_and_send()

    assert exc.value.delivery_uncertain is True


def test_report_generation_failure(
    production_email_settings,
):

    report_service = FakeReportService(error=WeeklyReportError("Airtable unavailable."))

    resend = FakeResend()

    service = ReportEmailService(
        report_service=report_service,
        resend=resend,
    )

    with pytest.raises(ReportEmailError):

        service.generate_and_send()

    assert resend.sent == []

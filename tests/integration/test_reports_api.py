import pytest

from fastapi.testclient import TestClient

from app.main import app
from app.core.config import settings
from app.api.routes.reports import get_weekly_report_service
from app.schemas.analytics import AnalyticsSummaryResponse
from app.schemas.reports import WeeklyReportResponse


class FakeWeeklyReportService:

    def generate_report(self, *, week_start=None):

        if week_start and week_start.weekday() != 0:
            raise ValueError("week_start must be a Monday.")

        start = week_start or __import__("datetime").date(2026, 12, 14)

        from datetime import timedelta

        end = start + timedelta(days=6)

        metrics = AnalyticsSummaryResponse(
            start_date=start,
            end_date=end,
            conversation_volume=10,
            ticket_volume=3,
            resolved_conversations=7,
            resolution_rate=70.0,
            escalated_conversations=3,
            escalation_rate=30.0,
            csat_responses=5,
            average_csat=4.6,
            daily_trends=[],
        )

        return WeeklyReportResponse(
            period_start=start,
            period_end=end,
            previous_period_start=start - timedelta(days=7),
            previous_period_end=start - timedelta(days=1),
            current_metrics=metrics,
            previous_metrics=metrics,
            metric_comparisons={},
            top_customer_intents=[],
            top_escalated_intents=[],
            top_escalation_reasons=[],
            insights=["Performance is stable."],
            data_notes=["Test data."],
            markdown_report="# Weekly Report",
        )


@pytest.fixture
def client(monkeypatch):

    monkeypatch.setattr(
        settings,
        "support_agent_api_key",
        "test-agent-secret",
    )

    original_overrides = app.dependency_overrides.copy()

    app.dependency_overrides[get_weekly_report_service] = (
        lambda: FakeWeeklyReportService()
    )

    try:

        with TestClient(app) as test_client:
            yield test_client

    finally:

        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)


def test_weekly_report_requires_authentication(client):

    response = client.get("/api/v1/reports/weekly")

    assert response.status_code == 401


def test_weekly_report_returns_report(client):

    response = client.get(
        "/api/v1/reports/weekly",
        headers={"X-Agent-API-Key": "test-agent-secret"},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["current_metrics"]["conversation_volume"] == 10
    assert data["insights"] == ["Performance is stable."]
    assert data["markdown_report"] == "# Weekly Report"


def test_weekly_report_accepts_monday(client):

    response = client.get(
        "/api/v1/reports/weekly",
        params={"week_start": "2026-12-14"},
        headers={"X-Agent-API-Key": "test-agent-secret"},
    )

    assert response.status_code == 200
    assert response.json()["period_start"] == "2026-12-14"


def test_weekly_report_rejects_non_monday(client):

    response = client.get(
        "/api/v1/reports/weekly",
        params={"week_start": "2026-12-29"},
        headers={"X-Agent-API-Key": "test-agent-secret"},
    )

    assert response.status_code == 422

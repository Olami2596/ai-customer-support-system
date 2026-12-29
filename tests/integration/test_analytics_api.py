import pytest

from fastapi.testclient import TestClient

from app.main import app
from app.core.config import settings
from app.api.routes.analytics import get_analytics_service
from app.schemas.analytics import AnalyticsSummaryResponse


class FakeAnalyticsService:

    def get_summary(self, *, start_date=None, end_date=None):

        if start_date and end_date and start_date > end_date:
            raise ValueError("Start date cannot be after end date.")

        return AnalyticsSummaryResponse(
            start_date=start_date,
            end_date=end_date,
            conversation_volume=10,
            ticket_volume=4,
            resolved_conversations=7,
            resolution_rate=70.0,
            escalated_conversations=3,
            escalation_rate=30.0,
            csat_responses=5,
            average_csat=4.6,
            daily_trends=[],
        )


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(
        settings,
        "support_agent_api_key",
        "test-agent-secret",
    )

    original_overrides = app.dependency_overrides.copy()

    app.dependency_overrides[get_analytics_service] = lambda: FakeAnalyticsService()

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)


def test_analytics_summary_requires_authentication(client):
    response = client.get("/api/v1/analytics/summary")

    assert response.status_code == 401


def test_analytics_summary_returns_metrics(client):
    response = client.get(
        "/api/v1/analytics/summary",
        headers={"X-Agent-API-Key": "test-agent-secret"},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["conversation_volume"] == 10
    assert data["ticket_volume"] == 4
    assert data["resolution_rate"] == 70.0
    assert data["escalation_rate"] == 30.0
    assert data["average_csat"] == 4.6


def test_analytics_summary_accepts_date_filters(client):
    response = client.get(
        "/api/v1/analytics/summary",
        params={
            "start_date": "2026-12-01",
            "end_date": "2026-12-29",
        },
        headers={"X-Agent-API-Key": "test-agent-secret"},
    )

    assert response.status_code == 200
    assert response.json()["start_date"] == "2026-12-01"
    assert response.json()["end_date"] == "2026-12-29"


def test_analytics_summary_rejects_invalid_date_range(client):
    response = client.get(
        "/api/v1/analytics/summary",
        params={
            "start_date": "2026-12-29",
            "end_date": "2026-12-01",
        },
        headers={"X-Agent-API-Key": "test-agent-secret"},
    )

    assert response.status_code == 422

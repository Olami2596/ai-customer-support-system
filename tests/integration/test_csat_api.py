import pytest

from fastapi.testclient import TestClient

from app.main import app
from app.api.routes.csat import get_csat_service
from app.services.csat_service import CSATError
from app.core.config import settings

class FakeCSATService:

    def submit_response(self, *, token, rating, feedback=None):
        if token == "invalid":
            raise CSATError("Invalid CSAT token.")

        return {
            "status": "submitted",
            "message": "Thank you for your feedback.",
        }

    def get_summary(self):
        return {
            "total_responses": 10,
            "average_rating": 4.5,
        }


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(
        settings,
        "support_agent_api_key",
        "test-agent-secret",
    )

    original_overrides = app.dependency_overrides.copy()

    app.dependency_overrides[get_csat_service] = lambda: FakeCSATService()

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)


def test_csat_form_returns_html(client):
    response = client.get(
        "/api/v1/csat/form",
        params={"token": "test-token"},
    )

    assert response.status_code == 200
    assert "How was your support experience?" in response.text
    assert "Submit feedback" in response.text


def test_csat_submission_endpoint(client):
    response = client.post(
        "/api/v1/csat/submit",
        json={
            "token": "valid-token",
            "rating": 5,
            "feedback": "Excellent service.",
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "submitted"


def test_csat_submission_rejects_invalid_token(client):
    response = client.post(
        "/api/v1/csat/submit",
        json={
            "token": "invalid",
            "rating": 5,
        },
    )

    assert response.status_code == 400


@pytest.mark.parametrize("rating", [0, 6, -1])
def test_csat_submission_rejects_invalid_rating(client, rating):
    response = client.post(
        "/api/v1/csat/submit",
        json={
            "token": "valid-token",
            "rating": rating,
        },
    )

    assert response.status_code == 422


def test_csat_submission_rejects_missing_token(client):
    response = client.post(
        "/api/v1/csat/submit",
        json={
            "rating": 5,
        },
    )

    assert response.status_code == 422


def test_csat_summary_endpoint(client):
    response = client.get(
        "/api/v1/csat/summary",
        headers={"X-Agent-API-Key": "test-agent-secret"},
    )

    assert response.status_code == 200

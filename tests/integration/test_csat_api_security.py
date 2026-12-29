import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.config import settings
from app.api.routes.csat import get_csat_service
from app.services.csat_service import CSATError


class FakeCSATService:
    def get_summary(self):
        raise CSATError("Test summary service reached.")


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(
        settings,
        "support_agent_api_key",
        "test-agent-secret",
    )

    monkeypatch.setitem(
        app.dependency_overrides,
        get_csat_service,
        lambda: FakeCSATService(),
    )

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.pop(get_csat_service, None)


def test_csat_summary_requires_agent_authentication(client):
    response = client.get("/api/v1/csat/summary")

    assert response.status_code == 401


def test_csat_summary_rejects_invalid_agent_key(client):
    response = client.get(
        "/api/v1/csat/summary",
        headers={"X-Agent-API-Key": "wrong-key"},
    )

    assert response.status_code == 401


def test_csat_summary_requires_configured_agent_key(
    client,
    monkeypatch,
):
    monkeypatch.setattr(
        settings,
        "support_agent_api_key",
        None,
    )

    response = client.get(
        "/api/v1/csat/summary",
        headers={"X-Agent-API-Key": "test-agent-secret"},
    )

    assert response.status_code == 503


def test_authenticated_agent_reaches_csat_summary_service(client):
    response = client.get(
        "/api/v1/csat/summary",
        headers={"X-Agent-API-Key": "test-agent-secret"},
    )

    assert response.status_code == 503
    assert response.json()["detail"] == ("Test summary service reached.")


def test_csat_form_remains_public(client):
    response = client.get(
        "/api/v1/csat/form",
        params={"token": "test-token"},
    )

    assert response.status_code == 200
    assert "How was your support experience?" in response.text

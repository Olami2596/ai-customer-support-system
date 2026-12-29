import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.config import settings
from app.api.routes.agent import (
    get_conversation_service,
    get_csat_service,
)
from app.services.conversation_service import (
    ConversationError,
    ConversationNotFoundError,
)

TEST_AGENT_KEY = "test-agent-key-for-integration-tests"


class FakeConversationService:

    def __init__(self, error=None, conversation=None):
        self.error = error
        self.conversation = conversation or {
            "conversation_id": "conversation-123",
            "status": "open",
            "updated_at": "2026-12-29T10:00:00+00:00",
            "resolved_at": None,
        }
        self.calls = []

    def update_status(self, conversation_id, status):
        self.calls.append((conversation_id, status))

        if self.error:
            raise self.error

        return {
            **self.conversation,
            "conversation_id": conversation_id,
            "status": status,
            "updated_at": "2026-12-29T10:00:00+00:00",
            "resolved_at": (
                "2026-12-29T10:00:00+00:00" if status == "resolved" else None
            ),
            "csat_survey": (
                {"status": "sent", "survey_id": "survey-123"}
                if status == "resolved"
                else None
            ),
        }

    def get_conversation(self, conversation_id):
        if self.error:
            raise self.error

        return {
            **self.conversation,
            "conversation_id": conversation_id,
        }


class FakeCSATService:

    def __init__(self, result=None, error=None):
        self.result = result or {
            "status": "sent",
            "survey_id": "survey-123",
            "message": "CSAT survey sent successfully.",
        }
        self.error = error
        self.calls = []

    def issue_survey(self, conversation):
        self.calls.append(conversation)

        if self.error:
            raise self.error

        return self.result


@pytest.fixture
def services(monkeypatch):
    monkeypatch.setattr(
        settings,
        "support_agent_api_key",
        TEST_AGENT_KEY,
    )

    conversation_service = FakeConversationService()
    csat_service = FakeCSATService()

    get_conversation_service.cache_clear()
    get_csat_service.cache_clear()

    app.dependency_overrides[get_conversation_service] = lambda: conversation_service
    app.dependency_overrides[get_csat_service] = lambda: csat_service

    try:
        with TestClient(app) as client:
            yield client, conversation_service, csat_service
    finally:
        app.dependency_overrides.clear()
        get_conversation_service.cache_clear()
        get_csat_service.cache_clear()


def test_agent_endpoint_rejects_missing_api_key(services):
    client, _, _ = services

    response = client.patch(
        "/api/v1/agent/conversations/conversation-123/status",
        json={"status": "resolved"},
    )

    assert response.status_code == 401


def test_agent_endpoint_rejects_invalid_api_key(services):
    client, _, _ = services

    response = client.patch(
        "/api/v1/agent/conversations/conversation-123/status",
        headers={"X-Agent-API-Key": "wrong-key"},
        json={"status": "resolved"},
    )

    assert response.status_code == 401


def test_agent_can_resolve_conversation(services):
    client, conversation_service, _ = services

    response = client.patch(
        "/api/v1/agent/conversations/conversation-123/status",
        headers={"X-Agent-API-Key": TEST_AGENT_KEY},
        json={"status": "resolved"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "resolved"
    assert response.json()["csat_survey"]["status"] == "sent"

    assert conversation_service.calls == [("conversation-123", "resolved")]


def test_agent_endpoint_rejects_invalid_status(services):
    client, _, _ = services

    response = client.patch(
        "/api/v1/agent/conversations/conversation-123/status",
        headers={"X-Agent-API-Key": TEST_AGENT_KEY},
        json={"status": "waiting"},
    )

    assert response.status_code == 422


def test_agent_endpoint_returns_404_for_missing_conversation(services):
    client, conversation_service, _ = services

    conversation_service.error = ConversationNotFoundError(
        "Conversation was not found."
    )

    response = client.patch(
        "/api/v1/agent/conversations/conversation-123/status",
        headers={"X-Agent-API-Key": TEST_AGENT_KEY},
        json={"status": "resolved"},
    )

    assert response.status_code == 404


def test_agent_endpoint_returns_503_for_service_failure(services):
    client, conversation_service, _ = services

    conversation_service.error = ConversationError("Airtable is unavailable.")

    response = client.patch(
        "/api/v1/agent/conversations/conversation-123/status",
        headers={"X-Agent-API-Key": TEST_AGENT_KEY},
        json={"status": "resolved"},
    )

    assert response.status_code == 503


def test_agent_can_retry_csat_survey(services):
    client, conversation_service, csat_service = services

    # CSAT surveys can only be issued for resolved conversations.
    conversation_service.conversation["status"] = "resolved"

    response = client.post(
        "/api/v1/agent/conversations/conversation-123/csat/retry",
        headers={"X-Agent-API-Key": TEST_AGENT_KEY},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "sent"
    assert len(csat_service.calls) == 1


def test_agent_cannot_retry_csat_for_open_conversation(services):
    client, conversation_service, csat_service = services

    conversation_service.conversation["status"] = "open"

    response = client.post(
        "/api/v1/agent/conversations/conversation-123/csat/retry",
        headers={"X-Agent-API-Key": TEST_AGENT_KEY},
    )

    assert response.status_code == 409
    assert csat_service.calls == []


def test_csat_retry_endpoint_rejects_missing_api_key(services):
    client, _, csat_service = services

    response = client.post(
        "/api/v1/agent/conversations/conversation-123/csat/retry",
    )

    assert response.status_code == 401
    assert csat_service.calls == []

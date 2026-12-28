import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.api.routes.support import get_support_service
from app.schemas.classification import IntentCategory
from app.schemas.support import SupportChatResponse
from app.services.support_service import SupportServiceError


class FakeSupportService:
    def handle_message(self, request):
        return SupportChatResponse(
            status="answered",
            message="The Professional plan costs $49 per month.",
            intent=IntentCategory.GENERAL_QUESTION,
            confidence=0.92,
            sources=[],
            llm_provider="gemini",
        )


@pytest.fixture
def client():
    get_support_service.cache_clear()

    app.dependency_overrides[get_support_service] = lambda: FakeSupportService()

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        get_support_service.cache_clear()


def test_chat_endpoint(client):
    response = client.post(
        "/api/v1/chat",
        json={"message": "How much does Professional cost?"},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "answered"
    assert data["intent"] == "general_question"
    assert data["confidence"] == 0.92


def test_chat_endpoint_rejects_empty_message(client):
    response = client.post(
        "/api/v1/chat",
        json={"message": "   "},
    )

    assert response.status_code == 422


def test_chat_endpoint_returns_503_when_support_service_fails():
    class FailedSupportService:
        def handle_message(self, request):
            raise SupportServiceError("Knowledge retrieval is temporarily unavailable.")

    app.dependency_overrides[get_support_service] = lambda: FailedSupportService()

    try:
        with TestClient(app) as test_client:
            response = test_client.post(
                "/api/v1/chat",
                json={"message": "How do I reset my password?"},
            )

        assert response.status_code == 503

    finally:
        app.dependency_overrides.clear()

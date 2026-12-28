import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.api.routes.classification import get_classification_service
from app.services.classification_service import ClassificationService


class FakeGeminiClient:
    def __init__(self, parsed=None, error=None):
        self.parsed = parsed
        self.error = error
        self.models = self

    def generate_content(self, **kwargs):
        if self.error:
            raise self.error

        return SimpleNamespace(
            parsed=self.parsed,
            text=None,
        )


class FakeGroqClient:
    def __init__(self, content=None, error=None):
        self.content = content
        self.error = error
        self.chat = self
        self.completions = self

    def create(self, **kwargs):
        if self.error:
            raise self.error

        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=self.content))]
        )


@pytest.fixture
def client():
    gemini = FakeGeminiClient(
        parsed={
            "intent": "general_question",
            "reason": "The customer is asking a general product question.",
        }
    )

    service = ClassificationService(gemini_client=gemini)

    app.dependency_overrides[get_classification_service] = lambda: service

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


def test_classification_endpoint(client):
    response = client.post(
        "/api/v1/classify",
        json={"message": "What plans does NexaFlow offer?"},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["intent"] == "general_question"
    assert data["provider"] == "gemini"
    assert data["model"]


def test_classification_rejects_empty_message(client):
    response = client.post(
        "/api/v1/classify",
        json={"message": "   "},
    )

    assert response.status_code == 422


def test_classification_returns_503_when_providers_fail():
    service = ClassificationService(
        gemini_client=FakeGeminiClient(error=RuntimeError("Gemini unavailable")),
        groq_client=FakeGroqClient(error=RuntimeError("Groq unavailable")),
    )

    app.dependency_overrides[get_classification_service] = lambda: service

    try:
        with TestClient(app) as test_client:
            response = test_client.post(
                "/api/v1/classify",
                json={"message": "I need help."},
            )

        assert response.status_code == 503

    finally:
        app.dependency_overrides.clear()

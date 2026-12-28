from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.api.routes.classification import get_classification_service
from app.services.classification_service import ClassificationService


class ScenarioGeminiClient:
    def __init__(self, intent, reason):
        self.intent = intent
        self.reason = reason
        self.models = self

    def generate_content(self, **kwargs):
        return SimpleNamespace(
            parsed={
                "intent": self.intent,
                "reason": self.reason,
            },
            text=None,
        )


SCENARIOS = [
    (
        "What subscription plans are available?",
        "general_question",
        "The customer is asking for subscription information.",
    ),
    (
        "I am very disappointed with the service.",
        "complaint",
        "The customer is expressing dissatisfaction.",
    ),
    (
        "I want a refund for my initial subscription payment.",
        "refund_request",
        "The customer explicitly requests a refund.",
    ),
    (
        "My workflow keeps failing when I run it.",
        "technical_issue",
        "The customer reports a workflow malfunction.",
    ),
]


@pytest.mark.parametrize(
    "message, expected_intent, reason",
    SCENARIOS,
)
def test_customer_intent_classification_e2e(
    message,
    expected_intent,
    reason,
):
    fake_gemini = ScenarioGeminiClient(
        intent=expected_intent,
        reason=reason,
    )

    service = ClassificationService(gemini_client=fake_gemini)

    app.dependency_overrides[get_classification_service] = lambda: service

    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/classify",
                json={"message": message},
            )

        assert response.status_code == 200

        data = response.json()

        assert data["intent"] == expected_intent
        assert data["provider"] == "gemini"
        assert data["reason"] == reason

    finally:
        app.dependency_overrides.clear()

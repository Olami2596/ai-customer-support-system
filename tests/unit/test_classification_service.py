import json
from types import SimpleNamespace

import pytest

from app.schemas.classification import (
    ClassificationOutput,
    IntentCategory,
)
from app.services.classification_service import (
    ClassificationError,
    ClassificationService,
)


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


def test_gemini_classifies_general_question():
    gemini = FakeGeminiClient(
        parsed={
            "intent": "general_question",
            "reason": "The customer is asking for product information.",
        }
    )

    service = ClassificationService(gemini_client=gemini)

    result = service.classify("What subscription plans does NexaFlow offer?")

    assert result.intent == IntentCategory.GENERAL_QUESTION
    assert result.provider == "gemini"


def test_groq_is_used_when_gemini_fails():
    gemini = FakeGeminiClient(error=RuntimeError("Gemini unavailable"))

    groq = FakeGroqClient(
        content=json.dumps(
            {
                "intent": "technical_issue",
                "reason": "The customer reports a platform malfunction.",
            }
        )
    )

    service = ClassificationService(
        gemini_client=gemini,
        groq_client=groq,
    )

    result = service.classify("My workflow keeps failing.")

    assert result.intent == IntentCategory.TECHNICAL_ISSUE
    assert result.provider == "groq"


def test_groq_is_used_when_gemini_returns_invalid_schema():
    gemini = FakeGeminiClient(
        parsed={
            "intent": "something_else",
            "reason": "Invalid intent category.",
        }
    )

    groq = FakeGroqClient(
        content=json.dumps(
            {
                "intent": "refund_request",
                "reason": "The customer explicitly requests a refund.",
            }
        )
    )

    service = ClassificationService(
        gemini_client=gemini,
        groq_client=groq,
    )

    result = service.classify("I want my payment refunded.")

    assert result.intent == IntentCategory.REFUND_REQUEST
    assert result.provider == "groq"


def test_classification_fails_when_both_providers_fail():
    gemini = FakeGeminiClient(error=RuntimeError("Gemini failed"))

    groq = FakeGroqClient(error=RuntimeError("Groq failed"))

    service = ClassificationService(
        gemini_client=gemini,
        groq_client=groq,
    )

    with pytest.raises(ClassificationError):
        service.classify("I need help.")


def test_groq_invalid_json_is_rejected():
    gemini = FakeGeminiClient(error=RuntimeError("Gemini failed"))

    groq = FakeGroqClient(content="not valid JSON")

    service = ClassificationService(
        gemini_client=gemini,
        groq_client=groq,
    )

    with pytest.raises(ClassificationError):
        service.classify("I need help.")


def test_no_provider_configured(monkeypatch):
    monkeypatch.setattr(
        "app.services.classification_service.settings.gemini_api_key",
        None,
    )
    monkeypatch.setattr(
        "app.services.classification_service.settings.groq_api_key",
        None,
    )

    service = ClassificationService()

    with pytest.raises(ClassificationError):
        service.classify("I need help.")

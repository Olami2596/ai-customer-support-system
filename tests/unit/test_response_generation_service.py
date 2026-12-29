import json
from types import SimpleNamespace

import pytest

from app.services.response_generation_service import (
    ResponseGenerationError,
    ResponseGenerationService,
)


class FakeGemini:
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


class FakeGroq:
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


SOURCES = [
    {
        "citation_id": "S1",
        "source_filename": "faq.txt",
        "section_title": "Subscription Plans And Pricing",
        "question_id": "2.1",
        "text": "Professional costs $49 per month.",
    }
]


def test_gemini_generates_grounded_answer():
    gemini = FakeGemini(
        parsed={
            "answer": "The Professional plan costs $49 per month.",
            "citations": ["S1"],
        }
    )

    service = ResponseGenerationService(gemini_client=gemini)

    result = service.generate(
        message="How much is Professional?",
        intent="general_question",
        sources=SOURCES,
    )

    assert result["provider"] == "gemini"
    assert result["citations"] == ["S1"]


def test_invalid_citation_is_rejected_and_groq_used():
    gemini = FakeGemini(
        parsed={
            "answer": "The Professional plan costs $49 per month.",
            "citations": ["FAKE_SOURCE"],
        }
    )

    groq = FakeGroq(
        content=json.dumps(
            {
                "answer": "The Professional plan costs $49 per month.",
                "citations": ["S1"],
            }
        )
    )

    service = ResponseGenerationService(
        gemini_client=gemini,
        groq_client=groq,
    )

    result = service.generate(
        message="How much is Professional?",
        intent="general_question",
        sources=SOURCES,
    )

    assert result["provider"] == "groq"
    assert result["citations"] == ["S1"]


def test_empty_sources_are_rejected():
    service = ResponseGenerationService(gemini_client=FakeGemini())

    with pytest.raises(ResponseGenerationError):
        service.generate(
            message="What is the refund policy?",
            intent="refund_request",
            sources=[],
        )


def test_conversation_history_is_included_as_context():
    prompt = ResponseGenerationService._build_prompt(
        message="Does that plan include priority support?",
        intent="general_question",
        sources=[
            {
                "citation_id": "S1",
                "source_filename": "faq.txt",
                "section_title": "Subscription Plans",
                "text": "The Professional plan costs $49 per month.",
            }
        ],
        conversation_history=[
            {
                "sender": "customer",
                "content": "What does the Professional plan cost?",
            },
            {
                "sender": "assistant",
                "content": "It costs $49 per month.",
            },
        ],
    )

    assert "What does the Professional plan cost?" in prompt
    assert "It costs $49 per month." in prompt
    assert "Does that plan include priority support?" in prompt
    assert "Do not treat previous assistant responses" in prompt

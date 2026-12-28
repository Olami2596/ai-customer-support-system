from types import SimpleNamespace

import pytest

from app.core.config import settings
from app.schemas.classification import IntentCategory
from app.schemas.support import SupportChatRequest
from app.services.classification_service import ClassificationError
from app.services.response_generation_service import ResponseGenerationError
from app.services.support_service import (
    SupportService,
    SupportServiceError,
)


class FakeClassifier:
    def __init__(self, intent=IntentCategory.GENERAL_QUESTION, error=None):
        self.intent = intent
        self.error = error

    def classify(self, message):
        if self.error:
            raise self.error

        return SimpleNamespace(intent=self.intent)


class FakeEmbedder:
    def embed_query(self, query):
        return [0.1] * 384


class FakePinecone:
    def __init__(self, results=None, error=None):
        self.results = (
            results
            if results is not None
            else [
                {
                    "id": "chunk-1",
                    "score": 0.75,
                    "text": "Professional costs $49 per month.",
                    "source_filename": "faq.txt",
                    "section_title": "Subscription Plans And Pricing",
                    "question_id": "2.1",
                    "document_hash": "abc123",
                },
                {
                    "id": "chunk-2",
                    "score": 0.65,
                    "text": "Professional includes advanced automation.",
                    "source_filename": "faq.txt",
                    "section_title": "Subscription Plans And Pricing",
                    "question_id": "2.3",
                    "document_hash": "abc123",
                },
                {
                    "id": "chunk-3",
                    "score": 0.55,
                    "text": "Customers can change their plans.",
                    "source_filename": "faq.txt",
                    "section_title": "Subscription Plans And Pricing",
                    "question_id": "2.5",
                    "document_hash": "abc123",
                },
            ]
        )
        self.error = error

    def search(self, query_embedding, top_k):
        if self.error:
            raise self.error

        return self.results[:top_k]


DEFAULT_RESPONSE = object()


class FakeResponseGenerator:
    def __init__(self, result=DEFAULT_RESPONSE, error=None):
        self.result = (
            {
                "answer": "The Professional plan costs $49 per month.",
                "citations": ["S1"],
                "provider": "gemini",
            }
            if result is DEFAULT_RESPONSE
            else result
        )
        self.error = error

    def generate(self, message, intent, sources):
        if self.error:
            raise self.error

        return self.result


class FakeZendesk:
    def __init__(self, result=None, error=None):
        self.result = (
            result
            if result is not None
            else {
                "status": "created",
                "ticket_id": 123,
            }
        )
        self.error = error
        self.called = False
        self.calls = []

    def create_escalation_ticket(self, **kwargs):
        self.called = True
        self.calls.append(kwargs)

        if self.error:
            raise self.error

        return self.result


class HighConfidenceScorer:
    def score(self, **kwargs):
        return 0.92


class LowConfidenceScorer:
    def score(self, **kwargs):
        return 0.55


class FakeFrustrationDetector:
    def __init__(self, frustrated=False):
        self.frustrated = frustrated

    def detect(self, message):
        return {
            "is_frustrated": self.frustrated,
            "signals": ["test_signal"] if self.frustrated else [],
        }


def build_service(
    intent=IntentCategory.GENERAL_QUESTION,
    confidence_scorer=None,
    frustration_detector=None,
    zendesk=None,
    pinecone=None,
    classifier=None,
    response_generator=None,
):
    return SupportService(
        classifier=classifier or FakeClassifier(intent),
        embedder=FakeEmbedder(),
        pinecone=pinecone or FakePinecone(),
        response_generator=response_generator or FakeResponseGenerator(),
        confidence_scorer=confidence_scorer or HighConfidenceScorer(),
        frustration_detector=frustration_detector or FakeFrustrationDetector(),
        zendesk=zendesk or FakeZendesk(),
    )


def test_support_service_returns_grounded_answer():
    service = build_service()

    result = service.handle_message(
        SupportChatRequest(message="How much does Professional cost?")
    )

    assert result.status == "answered"
    assert result.confidence >= 0.7
    assert result.message == "The Professional plan costs $49 per month."
    assert result.sources[0].citation_id == "S1"
    assert result.llm_provider == "gemini"
    assert result.zendesk_ticket_status == "not_required"


def test_frustrated_customer_is_escalated():
    zendesk = FakeZendesk()

    service = build_service(
        intent=IntentCategory.COMPLAINT,
        frustration_detector=FakeFrustrationDetector(True),
        zendesk=zendesk,
    )

    result = service.handle_message(
        SupportChatRequest(message="I am very disappointed with your service.")
    )

    assert result.status == "escalated"
    assert result.frustration_detected is True
    assert "customer_frustrated" in result.escalation_reasons
    assert zendesk.called is True


def test_low_confidence_customer_is_escalated():
    zendesk = FakeZendesk()

    service = build_service(
        confidence_scorer=LowConfidenceScorer(),
        zendesk=zendesk,
    )

    result = service.handle_message(
        SupportChatRequest(message="How much does Professional cost?")
    )

    assert result.status == "escalated"
    assert result.confidence == 0.55
    assert "low_confidence" in result.escalation_reasons
    assert zendesk.called is True


def test_failed_ticket_creation_does_not_return_ai_answer():
    zendesk = FakeZendesk(error=RuntimeError("Zendesk unavailable"))

    service = build_service(
        intent=IntentCategory.COMPLAINT,
        frustration_detector=FakeFrustrationDetector(True),
        zendesk=zendesk,
    )

    result = service.handle_message(
        SupportChatRequest(message="I am very disappointed with your service.")
    )

    assert result.status == "escalated"
    assert result.zendesk_ticket_status == "failed"
    assert result.zendesk_ticket_id is None


def test_classification_failure_raises_support_service_error():
    service = build_service(
        classifier=FakeClassifier(error=ClassificationError("All providers failed."))
    )

    with pytest.raises(SupportServiceError):
        service.handle_message(
            SupportChatRequest(message="How much does Professional cost?")
        )


def test_retrieval_failure_raises_support_service_error():
    service = build_service(
        pinecone=FakePinecone(error=RuntimeError("Pinecone unavailable."))
    )

    with pytest.raises(SupportServiceError):
        service.handle_message(
            SupportChatRequest(message="How much does Professional cost?")
        )


def test_no_relevant_sources_escalates_customer():
    zendesk = FakeZendesk()

    service = build_service(
        pinecone=FakePinecone(results=[]),
        zendesk=zendesk,
    )

    result = service.handle_message(
        SupportChatRequest(message="How much does Professional cost?")
    )

    assert result.status == "escalated"
    assert result.confidence == 0.0
    assert "insufficient_retrieval_evidence" in result.escalation_reasons
    assert zendesk.called is True


def test_weak_retrieval_evidence_escalates_customer():
    zendesk = FakeZendesk()

    weak_result = [
        {
            "id": "weak-chunk",
            "score": 0.32,
            "text": "Some unrelated information.",
            "source_filename": "faq.txt",
            "section_title": "Other",
            "question_id": None,
            "document_hash": "abc123",
        }
    ]

    service = build_service(
        pinecone=FakePinecone(results=weak_result),
        zendesk=zendesk,
    )

    result = service.handle_message(
        SupportChatRequest(message="How much does Professional cost?")
    )

    assert result.status == "escalated"
    assert "low_retrieval_relevance" in result.escalation_reasons
    assert zendesk.called is True


def test_response_generation_failure_escalates_customer():
    zendesk = FakeZendesk()

    service = build_service(
        response_generator=FakeResponseGenerator(
            error=ResponseGenerationError("Both LLM providers failed.")
        ),
        zendesk=zendesk,
    )

    result = service.handle_message(
        SupportChatRequest(message="How much does Professional cost?")
    )

    assert result.status == "escalated"
    assert "response_generation_failed" in result.escalation_reasons
    assert zendesk.called is True


@pytest.mark.parametrize(
    "malformed_result",
    [
        None,
        {},
        {"answer": "", "citations": ["S1"], "provider": "gemini"},
        {"answer": "An answer", "citations": [], "provider": "gemini"},
        {"answer": "An answer", "citations": ["INVALID"], "provider": "gemini"},
        {"answer": "An answer", "citations": ["S1"], "provider": "unknown"},
        {"answer": "An answer", "citations": "S1", "provider": "gemini"},
    ],
)
def test_malformed_generated_response_escalates_customer(malformed_result):
    zendesk = FakeZendesk()

    service = build_service(
        response_generator=FakeResponseGenerator(result=malformed_result),
        zendesk=zendesk,
    )

    result = service.handle_message(
        SupportChatRequest(message="How much does Professional cost?")
    )

    assert result.status == "escalated"
    assert "response_generation_failed" in result.escalation_reasons
    assert zendesk.called is True


def test_zendesk_not_configured_returns_clear_handoff_status():
    zendesk = FakeZendesk(
        result={
            "status": "not_configured",
            "ticket_id": None,
        }
    )

    service = build_service(
        intent=IntentCategory.COMPLAINT,
        frustration_detector=FakeFrustrationDetector(True),
        zendesk=zendesk,
    )

    result = service.handle_message(
        SupportChatRequest(message="I am very disappointed.")
    )

    assert result.status == "escalated"
    assert result.zendesk_ticket_status == "not_configured"
    assert result.zendesk_ticket_id is None


def test_zendesk_receives_customer_and_knowledge_context():
    zendesk = FakeZendesk()

    service = build_service(
        intent=IntentCategory.COMPLAINT,
        frustration_detector=FakeFrustrationDetector(True),
        zendesk=zendesk,
    )

    request = SupportChatRequest(
        message="I am very disappointed with your service.",
        customer_email="customer@example.com",
        customer_name="Test Customer",
        request_id="support-request-123",
    )

    service.handle_message(request)

    assert zendesk.called is True

    ticket_data = zendesk.calls[0]

    assert ticket_data["idempotency_key"] == "support-request-123"
    assert ticket_data["customer_message"] == request.message
    assert ticket_data["customer_email"] == "customer@example.com"
    assert ticket_data["customer_name"] == "Test Customer"
    assert ticket_data["intent"] == "complaint"
    assert ticket_data["sources"]


def test_frustration_escalation_does_not_generate_ai_answer():
    zendesk = FakeZendesk()

    class UnexpectedResponseGenerator:
        def generate(self, **kwargs):
            raise AssertionError(
                "The response generator should not run for frustrated customers."
            )

    service = build_service(
        intent=IntentCategory.COMPLAINT,
        frustration_detector=FakeFrustrationDetector(True),
        response_generator=UnexpectedResponseGenerator(),
        zendesk=zendesk,
    )

    result = service.handle_message(
        SupportChatRequest(message="I am very disappointed.")
    )

    assert result.status == "escalated"
    assert zendesk.called is True


def test_confidence_threshold_is_applied():
    zendesk = FakeZendesk()

    class ThresholdScorer:
        def score(self, **kwargs):
            return settings.confidence_threshold

    service = build_service(
        confidence_scorer=ThresholdScorer(),
        zendesk=zendesk,
    )

    result = service.handle_message(
        SupportChatRequest(message="How much does Professional cost?")
    )

    assert result.status == "answered"
    assert result.confidence == settings.confidence_threshold
    assert zendesk.called is False


class MultiIntentFakeClassifier:
    def __init__(self, issues):
        self.issues = issues

    def classify(self, message):
        return SimpleNamespace(
            intent=self.issues[0]["intent"],
            reason="Multiple customer issues identified.",
            issues=[SimpleNamespace(**issue) for issue in self.issues],
        )


class TrackingEmbedder:
    def __init__(self):
        self.queries = []

    def embed_query(self, query):
        self.queries.append(query)
        return [0.1] * 384


class SequentialFakePinecone:
    def __init__(self, search_results):
        self.search_results = search_results
        self.queries = []

    def search(self, query_embedding, top_k):
        self.queries.append(query_embedding)
        index = len(self.queries) - 1
        return self.search_results[index][:top_k]


class CapturingResponseGenerator:
    def __init__(self, citations=None):
        self.citations = citations or ["S1", "S2"]
        self.called = False
        self.received_intent = None
        self.received_sources = None

    def generate(self, message, intent, sources):
        self.called = True
        self.received_intent = intent
        self.received_sources = sources

        return {
            "answer": (
                "I understand both issues. Our support team can "
                "help with your payment and dashboard access."
            ),
            "citations": self.citations,
            "provider": "gemini",
        }


class SequenceConfidenceScorer:
    def __init__(self, scores):
        self.scores = scores
        self.calls = []

    def score(self, results, citations, intent):
        self.calls.append(
            {
                "results": results,
                "citations": citations,
                "intent": intent,
            }
        )

        return self.scores[len(self.calls) - 1]


def make_multi_intent_issue(intent, description, query):
    return {
        "intent": intent,
        "issue_description": description,
        "search_query": query,
    }


def make_knowledge_chunk(
    chunk_id,
    text,
    score=0.80,
):
    return {
        "id": chunk_id,
        "score": score,
        "text": text,
        "source_filename": "support_knowledge.txt",
        "section_title": "Customer Support",
        "question_id": None,
        "document_hash": "multi-intent-test",
    }


def build_multi_intent_service(
    issues,
    search_results,
    response_generator=None,
    confidence_scorer=None,
    zendesk=None,
):
    embedder = TrackingEmbedder()
    pinecone = SequentialFakePinecone(search_results)

    service = SupportService(
        classifier=MultiIntentFakeClassifier(issues),
        embedder=embedder,
        pinecone=pinecone,
        response_generator=(response_generator or CapturingResponseGenerator()),
        confidence_scorer=(
            confidence_scorer or SequenceConfidenceScorer([0.90] * len(issues))
        ),
        frustration_detector=FakeFrustrationDetector(),
        zendesk=zendesk or FakeZendesk(),
    )

    return service, embedder, pinecone


def test_multi_intent_customer_receives_combined_grounded_answer():
    issues = [
        make_multi_intent_issue(
            IntentCategory.REFUND_REQUEST,
            "Customer was charged twice.",
            "duplicate subscription payment refund",
        ),
        make_multi_intent_issue(
            IntentCategory.TECHNICAL_ISSUE,
            "Customer cannot access the dashboard.",
            "dashboard login and access troubleshooting",
        ),
    ]

    search_results = [
        [
            make_knowledge_chunk(
                "refund-1",
                "Customers can request a refund for duplicate charges.",
            )
        ],
        [
            make_knowledge_chunk(
                "technical-1",
                "Dashboard access problems can be resolved through login troubleshooting.",
            )
        ],
    ]

    generator = CapturingResponseGenerator(["S1", "S2"])
    scorer = SequenceConfidenceScorer([0.91, 0.84])

    service, embedder, pinecone = build_multi_intent_service(
        issues,
        search_results,
        response_generator=generator,
        confidence_scorer=scorer,
    )

    result = service.handle_message(
        SupportChatRequest(
            message=(
                "I was charged twice this month, " "and I cannot access my dashboard."
            )
        )
    )

    assert result.status == "answered"

    assert result.intent == IntentCategory.REFUND_REQUEST

    assert result.identified_intents == [
        IntentCategory.REFUND_REQUEST,
        IntentCategory.TECHNICAL_ISSUE,
    ]

    assert result.confidence == 0.84

    assert len(embedder.queries) == 2

    assert embedder.queries == [
        "duplicate subscription payment refund",
        "dashboard login and access troubleshooting",
    ]

    assert len(pinecone.queries) == 2

    assert len(scorer.calls) == 2

    assert generator.called is True

    assert "refund_request" in generator.received_intent
    assert "technical_issue" in generator.received_intent

    assert len(generator.received_sources) == 2

    assert len(result.sources) == 2


def test_multi_intent_escalates_when_one_issue_has_no_evidence():
    issues = [
        make_multi_intent_issue(
            IntentCategory.REFUND_REQUEST,
            "Duplicate payment.",
            "duplicate payment refund",
        ),
        make_multi_intent_issue(
            IntentCategory.TECHNICAL_ISSUE,
            "Dashboard inaccessible.",
            "dashboard access troubleshooting",
        ),
    ]

    search_results = [
        [
            make_knowledge_chunk(
                "refund-1",
                "Duplicate payments may qualify for a refund.",
            )
        ],
        [],
    ]

    zendesk = FakeZendesk()
    generator = CapturingResponseGenerator()

    service, _, _ = build_multi_intent_service(
        issues,
        search_results,
        response_generator=generator,
        zendesk=zendesk,
    )

    result = service.handle_message(
        SupportChatRequest(
            message="I was charged twice and cannot access my dashboard."
        )
    )

    assert result.status == "escalated"

    assert "insufficient_evidence_for_technical_issue" in result.escalation_reasons

    assert zendesk.called is True

    # The AI must not generate an answer when one issue lacks evidence.
    assert generator.called is False


def test_multi_intent_uses_lowest_individual_confidence():
    issues = [
        make_multi_intent_issue(
            IntentCategory.REFUND_REQUEST,
            "Duplicate payment.",
            "duplicate payment refund",
        ),
        make_multi_intent_issue(
            IntentCategory.TECHNICAL_ISSUE,
            "Dashboard inaccessible.",
            "dashboard access troubleshooting",
        ),
    ]

    search_results = [
        [
            make_knowledge_chunk(
                "refund-1",
                "Duplicate charges may qualify for a refund.",
            )
        ],
        [
            make_knowledge_chunk(
                "technical-1",
                "Dashboard access troubleshooting steps.",
            )
        ],
    ]

    scorer = SequenceConfidenceScorer([0.93, 0.54])
    zendesk = FakeZendesk()

    service, _, _ = build_multi_intent_service(
        issues,
        search_results,
        confidence_scorer=scorer,
        zendesk=zendesk,
    )

    result = service.handle_message(
        SupportChatRequest(
            message="I was charged twice and cannot access my dashboard."
        )
    )

    assert result.status == "escalated"

    assert result.confidence == 0.54

    assert "low_confidence" in result.escalation_reasons

    assert len(scorer.calls) == 2

    assert zendesk.called is True


def test_duplicate_evidence_is_merged_across_intents():
    issues = [
        make_multi_intent_issue(
            IntentCategory.REFUND_REQUEST,
            "Duplicate payment.",
            "duplicate payment refund",
        ),
        make_multi_intent_issue(
            IntentCategory.TECHNICAL_ISSUE,
            "Dashboard problem.",
            "dashboard troubleshooting",
        ),
    ]

    shared_chunk = make_knowledge_chunk(
        "shared-1",
        "Contact support for assistance with account and billing problems.",
    )

    search_results = [
        [shared_chunk],
        [shared_chunk],
    ]

    generator = CapturingResponseGenerator(["S1"])
    scorer = SequenceConfidenceScorer([0.90, 0.88])

    service, _, _ = build_multi_intent_service(
        issues,
        search_results,
        response_generator=generator,
        confidence_scorer=scorer,
    )

    result = service.handle_message(
        SupportChatRequest(
            message="I was charged twice and cannot access my dashboard."
        )
    )

    assert result.status == "answered"

    # Only one copy of the shared document should reach generation.
    assert len(generator.received_sources) == 1

    merged_source = generator.received_sources[0]

    assert merged_source["citation_id"] == "S1"

    assert merged_source["issue_keys"] == ["I1", "I2"]

    assert len(scorer.calls) == 2

    assert len(result.sources) == 1


def test_two_technical_issues_are_scored_independently():
    issues = [
        make_multi_intent_issue(
            IntentCategory.TECHNICAL_ISSUE,
            "Customer cannot log in.",
            "account login troubleshooting",
        ),
        make_multi_intent_issue(
            IntentCategory.TECHNICAL_ISSUE,
            "Customer experiences slow dashboard loading.",
            "dashboard performance and loading speed",
        ),
    ]

    search_results = [
        [
            make_knowledge_chunk(
                "login-1",
                "Login troubleshooting and password recovery.",
            )
        ],
        [
            make_knowledge_chunk(
                "performance-1",
                "Dashboard performance and loading speed troubleshooting.",
            )
        ],
    ]

    scorer = SequenceConfidenceScorer([0.92, 0.86])

    service, embedder, _ = build_multi_intent_service(
        issues,
        search_results,
        confidence_scorer=scorer,
    )

    result = service.handle_message(
        SupportChatRequest(
            message=("I cannot log in, and my dashboard takes " "too long to load.")
        )
    )

    assert result.status == "answered"

    assert len(embedder.queries) == 2

    assert len(scorer.calls) == 2

    assert result.confidence == 0.86

    # Both issues have the same category, but remain separate issues.
    assert result.identified_intents == [IntentCategory.TECHNICAL_ISSUE]

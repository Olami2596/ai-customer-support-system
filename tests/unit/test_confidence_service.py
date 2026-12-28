from app.schemas.classification import IntentCategory
from app.services.confidence_service import ConfidenceScorer


def test_high_relevance_and_grounding_produce_high_confidence():
    results = [
        {"score": 0.75, "text": "NexaFlow offers a refund within 14 days."},
        {"score": 0.65, "text": "Refund requests are subject to review."},
        {"score": 0.55, "text": "Contact support to request a refund."},
    ]

    score = ConfidenceScorer().score(
        results=results,
        citations=["S1"],
        intent=IntentCategory.REFUND_REQUEST,
    )

    assert score >= 0.7


def test_no_citations_produce_zero_confidence():
    results = [
        {"score": 0.85, "text": "Relevant product information."},
    ]

    score = ConfidenceScorer().score(
        results=results,
        citations=[],
        intent=IntentCategory.GENERAL_QUESTION,
    )

    assert score == 0.0


def test_missing_intent_evidence_reduces_confidence():
    results = [
        {"score": 0.75, "text": "Customers can cancel subscriptions."},
        {"score": 0.65, "text": "Access remains available until renewal."},
        {"score": 0.55, "text": "Subscriptions can be reactivated."},
    ]

    score = ConfidenceScorer().score(
        results=results,
        citations=["S1"],
        intent=IntentCategory.REFUND_REQUEST,
    )

    assert score < 0.7

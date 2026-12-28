from app.schemas.classification import IntentCategory


class ConfidenceScorer:
    """
    Heuristic confidence score based on retrieval and answer grounding.

    The weights are provisional and must be evaluated against
    realistic support scenarios before production use.
    """

    INTENT_TERMS = {
        IntentCategory.REFUND_REQUEST: (
            "refund",
            "refundable",
            "renewal payment",
            "refund eligibility",
        ),
        IntentCategory.TECHNICAL_ISSUE: (
            "troubleshooting",
            "error",
            "workflow",
            "integration",
            "login",
            "password",
            "performance",
            "slow",
        ),
        IntentCategory.COMPLAINT: (
            "support",
            "customer service",
            "complaint",
            "service",
        ),
        IntentCategory.GENERAL_QUESTION: (),
    }

    def score(
        self,
        results: list[dict],
        citations: list[str],
        intent: IntentCategory,
    ) -> float:

        if not results or not citations:
            return 0.0

        ordered = sorted(
            results,
            key=lambda item: float(item.get("score") or 0),
            reverse=True,
        )

        top_score = float(ordered[0].get("score") or 0)

        # Map observed cosine similarities to a provisional 0–1 range.
        similarity = max(
            0.0,
            min(1.0, (top_score - 0.30) / 0.45),
        )

        relevant_count = sum(
            1 for item in ordered if float(item.get("score") or 0) >= 0.40
        )

        coverage = min(relevant_count / 3, 1.0)

        combined_text = " ".join(
            str(item.get("text") or "").casefold() for item in ordered
        )

        intent_terms = self.INTENT_TERMS[intent]

        if not intent_terms:
            intent_alignment = 1.0
        else:
            intent_alignment = (
                1.0 if any(term in combined_text for term in intent_terms) else 0.0
            )

        # Citations are validated against the actual retrieved sources
        # before they reach this method.
        grounding = 1.0 if citations else 0.0

        confidence = (
            0.30 * similarity
            + 0.15 * coverage
            + 0.35 * intent_alignment
            + 0.20 * grounding
        )
        return round(max(0.0, min(1.0, confidence)), 4)

class FrustrationDetector:
    """
    Lightweight, deterministic frustration detection.

    This is a routing signal, not a psychological assessment.
    """

    STRONG_SIGNALS = (
        "very disappointed",
        "extremely disappointed",
        "furious",
        "i am angry",
        "i'm angry",
        "fed up",
        "unacceptable",
        "ridiculous",
        "terrible service",
        "worst experience",
        "waste of time",
        "still not fixed",
        "again and again",
        "third time",
        "fourth time",
        "no one is helping",
        "nobody is helping",
        "i want to speak to a human",
        "speak to a real person",
        "cancel my account immediately",
    )

    def detect(self, message: str) -> dict:
        normalized = message.casefold()

        signals = [signal for signal in self.STRONG_SIGNALS if signal in normalized]

        return {
            "is_frustrated": bool(signals),
            "signals": signals,
        }

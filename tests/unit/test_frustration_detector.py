from app.services.frustration_detector import FrustrationDetector


def test_detects_disappointment():
    result = FrustrationDetector().detect("I am very disappointed with your service.")

    assert result["is_frustrated"] is True


def test_detects_repeated_failure():
    result = FrustrationDetector().detect(
        "This is the third time. It is still not fixed."
    )

    assert result["is_frustrated"] is True


def test_normal_question_is_not_frustrated():
    result = FrustrationDetector().detect("How do I upgrade my subscription?")

    assert result["is_frustrated"] is False
    assert result["signals"] == []

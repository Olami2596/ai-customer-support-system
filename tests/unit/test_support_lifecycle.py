from app.schemas.classification import IntentCategory
from app.schemas.support import SupportChatRequest
from app.services.support_service import SupportService


def test_explicit_request_id_is_preserved():
    request = SupportChatRequest(
        message="I need a refund.",
        customer_email="customer@example.com",
        request_id="client-request-123",
    )

    key = SupportService._idempotency_key(
        request,
        IntentCategory.REFUND_REQUEST,
    )

    assert key == "client-request-123"


def test_fallback_idempotency_key_is_stable_within_time_window(
    monkeypatch,
):
    import app.services.support_service as support_module

    monkeypatch.setattr(
        support_module.time,
        "time",
        lambda: 600,
    )

    request = SupportChatRequest(
        message="I need a refund.",
        customer_email="customer@example.com",
    )

    first_key = SupportService._idempotency_key(
        request,
        IntentCategory.REFUND_REQUEST,
    )

    second_key = SupportService._idempotency_key(
        request,
        IntentCategory.REFUND_REQUEST,
    )

    assert first_key == second_key


def test_fallback_idempotency_key_changes_after_time_window(
    monkeypatch,
):
    import app.services.support_service as support_module

    current_time = {"value": 600}

    monkeypatch.setattr(
        support_module.time,
        "time",
        lambda: current_time["value"],
    )

    request = SupportChatRequest(
        message="I need a refund.",
        customer_email="customer@example.com",
    )

    first_key = SupportService._idempotency_key(
        request,
        IntentCategory.REFUND_REQUEST,
    )

    current_time["value"] = 1200

    second_key = SupportService._idempotency_key(
        request,
        IntentCategory.REFUND_REQUEST,
    )

    assert first_key != second_key


def test_different_customers_receive_different_fallback_keys(
    monkeypatch,
):
    import app.services.support_service as support_module

    monkeypatch.setattr(
        support_module.time,
        "time",
        lambda: 600,
    )

    first_request = SupportChatRequest(
        message="I need a refund.",
        customer_email="customer1@example.com",
    )

    second_request = SupportChatRequest(
        message="I need a refund.",
        customer_email="customer2@example.com",
    )

    first_key = SupportService._idempotency_key(
        first_request,
        IntentCategory.REFUND_REQUEST,
    )

    second_key = SupportService._idempotency_key(
        second_request,
        IntentCategory.REFUND_REQUEST,
    )

    assert first_key != second_key

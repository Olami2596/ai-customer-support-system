import httpx
import pytest

from app.core.config import settings
from app.integrations.resend_client import (
    ResendClient,
    ResendError,
)


@pytest.fixture
def configured_resend(monkeypatch):
    monkeypatch.setattr(settings, "resend_api_key", "test-api-key")
    monkeypatch.setattr(settings, "sender_email", "test@example.com")
    monkeypatch.setattr(settings, "resend_timeout_seconds", 5)

    return settings


def make_client(handler):
    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)

    return ResendClient(client=client)


def test_successful_email_delivery(configured_resend):
    def handler(request):
        return httpx.Response(
            200,
            json={"id": "email-123"},
        )

    client = make_client(handler)

    result = client.send_email(
        recipient="customer@example.com",
        subject="Test",
        html="<p>Hello</p>",
    )

    assert result["id"] == "email-123"


def test_http_4xx_is_definite_rejection(configured_resend):
    def handler(request):
        return httpx.Response(
            400,
            json={"message": "Invalid recipient"},
        )

    client = make_client(handler)

    with pytest.raises(ResendError) as exc:
        client.send_email(
            recipient="customer@example.com",
            subject="Test",
            html="<p>Hello</p>",
        )

    assert exc.value.delivery_uncertain is False


def test_http_5xx_is_uncertain(configured_resend):
    def handler(request):
        return httpx.Response(
            500,
            json={"message": "Server error"},
        )

    client = make_client(handler)

    with pytest.raises(ResendError) as exc:
        client.send_email(
            recipient="customer@example.com",
            subject="Test",
            html="<p>Hello</p>",
        )

    assert exc.value.delivery_uncertain is True


def test_timeout_is_uncertain(configured_resend):
    def handler(request):
        raise httpx.ReadTimeout("Request timed out")

    client = make_client(handler)

    with pytest.raises(ResendError) as exc:
        client.send_email(
            recipient="customer@example.com",
            subject="Test",
            html="<p>Hello</p>",
        )

    assert exc.value.delivery_uncertain is True


def test_missing_resend_configuration_is_rejected(monkeypatch):
    monkeypatch.setattr(settings, "resend_api_key", None)
    monkeypatch.setattr(settings, "sender_email", None)

    client = ResendClient(
        client=httpx.Client(
            transport=httpx.MockTransport(lambda request: httpx.Response(200))
        )
    )

    with pytest.raises(ResendError) as exc:
        client.send_email(
            recipient="customer@example.com",
            subject="Test",
            html="<p>Hello</p>",
        )

    assert exc.value.delivery_uncertain is False


def test_missing_email_id_is_uncertain(configured_resend):
    def handler(request):
        return httpx.Response(200, json={"message": "Accepted"})

    client = make_client(handler)

    with pytest.raises(ResendError) as exc:
        client.send_email(
            recipient="customer@example.com",
            subject="Test",
            html="<p>Hello</p>",
        )

    assert exc.value.delivery_uncertain is True

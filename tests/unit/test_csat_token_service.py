import json
import time

import pytest

from app.core.config import settings
from app.services.csat_token_service import (
    CSATTokenError,
    CSATTokenService,
)


@pytest.fixture
def token_service(monkeypatch):
    monkeypatch.setattr(settings, "secret_key", "test-secret-key")
    monkeypatch.setattr(settings, "csat_token_expiry_hours", 72)

    return CSATTokenService()


def test_generates_and_verifies_token(token_service):
    token = token_service.generate(
        conversation_id="conversation-123",
        survey_id="survey-123",
    )

    payload = token_service.verify(token)

    assert payload["conversation_id"] == "conversation-123"
    assert payload["survey_id"] == "survey-123"
    assert payload["exp"] > int(time.time())


def test_rejects_tampered_token(token_service):
    token = token_service.generate(
        conversation_id="conversation-123",
        survey_id="survey-123",
    )

    encoded_payload, signature = token.split(".")

    tampered_signature = ("A" if signature[0] != "A" else "B") + signature[1:]

    with pytest.raises(CSATTokenError):
        token_service.verify(f"{encoded_payload}.{tampered_signature}")


def test_rejects_expired_token(token_service, monkeypatch):
    token = token_service.generate(
        conversation_id="conversation-123",
        survey_id="survey-123",
    )

    original_time = time.time

    monkeypatch.setattr(
        "app.services.csat_token_service.time.time",
        lambda: original_time() + 73 * 3600,
    )

    with pytest.raises(CSATTokenError, match="expired"):
        token_service.verify(token)


@pytest.mark.parametrize(
    "token",
    [
        "",
        "invalid",
        "one.two.three",
        "abc.def",
        None,
    ],
)
def test_rejects_malformed_tokens(token_service, token):
    with pytest.raises(CSATTokenError):
        token_service.verify(token)


def test_rejects_missing_identifiers(token_service):
    with pytest.raises(CSATTokenError):
        token_service.generate(
            conversation_id="",
            survey_id="survey-123",
        )


def test_rejects_missing_secret(monkeypatch):
    monkeypatch.setattr(settings, "secret_key", None)

    with pytest.raises(CSATTokenError, match="SECRET_KEY"):
        CSATTokenService()


def test_rejects_invalid_expiry(monkeypatch):
    monkeypatch.setattr(settings, "secret_key", "test-secret-key")
    monkeypatch.setattr(settings, "csat_token_expiry_hours", 0)

    service = CSATTokenService()

    with pytest.raises(CSATTokenError, match="expiry"):
        service.generate(
            conversation_id="conversation-123",
            survey_id="survey-123",
        )

from urllib.parse import parse_qs

import httpx
import json
import sqlite3

import pytest

from app.core.config import settings
from app.services.zendesk_service import (
    TicketIdempotencyStore,
    ZendeskService,
)


def configure_zendesk(monkeypatch):
    monkeypatch.setattr(settings, "zendesk_subdomain", "example")
    monkeypatch.setattr(settings, "zendesk_client_id", "test-client-id")
    monkeypatch.setattr(settings, "zendesk_client_secret", "test-client-secret")
    monkeypatch.setattr(
        settings,
        "zendesk_oauth_scope",
        "tickets:read tickets:write",
    )
    monkeypatch.setattr(settings, "zendesk_max_retries", 0)


def oauth_response(request):
    return httpx.Response(
        200,
        json={
            "access_token": "test-access-token",
            "token_type": "Bearer",
            "expires_in": 1800,
        },
        request=request,
    )


def test_ticket_idempotency_store_prevents_duplicate_reservations(
    tmp_path,
):
    store = TicketIdempotencyStore(tmp_path / "tickets.sqlite3")

    first_status, _ = store.reserve("request-123")

    assert first_status == "reserved"

    store.mark_created("request-123", 456)

    second_status, ticket_id = store.reserve("request-123")

    assert second_status == "created"
    assert ticket_id == 456


def test_zendesk_configuration_uses_oauth(monkeypatch):
    configure_zendesk(monkeypatch)

    service = ZendeskService(
        client=httpx.Client(
            transport=httpx.MockTransport(lambda request: oauth_response(request))
        ),
        store=TicketIdempotencyStore(":memory:"),
    )

    assert service.configured is True
    assert service.base_url == "https://example.zendesk.com/api/v2"
    assert service.oauth_url == "https://example.zendesk.com/oauth/tokens"


def test_zendesk_obtains_oauth_access_token(monkeypatch):
    configure_zendesk(monkeypatch)

    requests = []

    def handler(request):
        requests.append(request)

        assert request.url.path == "/oauth/tokens"
        assert request.method == "POST"

        form = parse_qs(request.content.decode())

        assert form["grant_type"] == ["client_credentials"]
        assert form["client_id"] == ["test-client-id"]
        assert form["client_secret"] == ["test-client-secret"]
        assert form["scope"] == ["tickets:read tickets:write"]

        return oauth_response(request)

    client = httpx.Client(transport=httpx.MockTransport(handler))

    service = ZendeskService(
        client=client,
        store=TicketIdempotencyStore(":memory:"),
    )

    token = service._get_access_token()

    assert token == "test-access-token"
    assert len(requests) == 1


def test_zendesk_caches_oauth_access_token(monkeypatch):
    configure_zendesk(monkeypatch)

    token_requests = []

    def handler(request):
        if request.url.path == "/oauth/tokens":
            token_requests.append(request)
            return oauth_response(request)

        raise AssertionError("Unexpected API request.")

    client = httpx.Client(transport=httpx.MockTransport(handler))

    service = ZendeskService(
        client=client,
        store=TicketIdempotencyStore(":memory:"),
    )

    first_token = service._get_access_token()
    second_token = service._get_access_token()

    assert first_token == second_token
    assert len(token_requests) == 1


def test_zendesk_renews_expired_token(monkeypatch):
    configure_zendesk(monkeypatch)

    token_requests = []

    def handler(request):
        if request.url.path == "/oauth/tokens":
            token_requests.append(request)

            return httpx.Response(
                200,
                json={
                    "access_token": f"test-token-{len(token_requests)}",
                    "token_type": "Bearer",
                    "expires_in": 1800,
                },
                request=request,
            )

        raise AssertionError("Unexpected API request.")

    client = httpx.Client(transport=httpx.MockTransport(handler))

    service = ZendeskService(
        client=client,
        store=TicketIdempotencyStore(":memory:"),
    )

    first_token = service._get_access_token()

    # Simulate a token that has expired.
    service._token_expires_at = 0

    second_token = service._get_access_token()

    assert first_token == "test-token-1"
    assert second_token == "test-token-2"
    assert len(token_requests) == 2


def test_zendesk_refreshes_token_after_401(monkeypatch):
    configure_zendesk(monkeypatch)

    token_requests = []
    api_requests = []

    def handler(request):
        if request.url.path == "/oauth/tokens":
            token_requests.append(request)
            return oauth_response(request)

        api_requests.append(request)

        if len(api_requests) == 1:
            return httpx.Response(
                401,
                json={"error": "invalid_token"},
                request=request,
            )

        assert request.headers["Authorization"] == "Bearer test-access-token"

        return httpx.Response(
            200,
            json={"tickets": []},
            request=request,
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))

    service = ZendeskService(
        client=client,
        store=TicketIdempotencyStore(":memory:"),
    )

    result = service._find_existing_ticket("request-401")

    assert result is None
    assert len(token_requests) == 2
    assert len(api_requests) == 2


def test_zendesk_returns_existing_ticket_without_creating_again(
    tmp_path,
    monkeypatch,
):
    configure_zendesk(monkeypatch)

    store = TicketIdempotencyStore(tmp_path / "tickets.sqlite3")

    store.reserve("request-456")
    store.mark_created("request-456", 789)

    def handler(request):
        raise AssertionError("No HTTP request should be made for an existing ticket.")

    client = httpx.Client(transport=httpx.MockTransport(handler))

    service = ZendeskService(
        client=client,
        store=store,
    )

    result = service.create_escalation_ticket(
        idempotency_key="request-456",
        customer_message="I need human support.",
        intent="complaint",
        confidence=0.4,
        escalation_reasons=["low_confidence"],
        sources=[],
    )

    assert result["status"] == "already_exists"
    assert result["ticket_id"] == 789


def test_zendesk_creates_ticket_once(
    tmp_path,
    monkeypatch,
):
    configure_zendesk(monkeypatch)

    requests = []
    api_requests = []

    def handler(request):
        requests.append(request)

        if request.url.path == "/oauth/tokens":
            return oauth_response(request)

        api_requests.append(request)

        if request.method == "GET":
            assert request.headers["Authorization"] == ("Bearer test-access-token")

            return httpx.Response(
                200,
                json={"tickets": []},
                request=request,
            )

        assert request.method == "POST"

        assert request.headers["Authorization"] == ("Bearer test-access-token")

        payload = request.read().decode()

        assert '"external_id":"request-789"' in payload
        assert '"public":false' in payload

        return httpx.Response(
            201,
            json={"ticket": {"id": 321}},
            request=request,
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))

    store = TicketIdempotencyStore(tmp_path / "tickets.sqlite3")

    service = ZendeskService(
        client=client,
        store=store,
    )

    arguments = {
        "idempotency_key": "request-789",
        "customer_message": "I need a human agent.",
        "intent": "complaint",
        "confidence": 0.5,
        "escalation_reasons": ["customer_frustrated"],
        "sources": [],
    }

    first = service.create_escalation_ticket(**arguments)
    second = service.create_escalation_ticket(**arguments)

    assert first["status"] == "created"
    assert first["ticket_id"] == 321

    assert second["status"] == "already_exists"
    assert second["ticket_id"] == 321

    # One OAuth request, one lookup and one ticket creation.
    assert len(requests) == 3
    assert len(api_requests) == 2

    assert api_requests[0].method == "GET"
    assert api_requests[1].method == "POST"


def test_zendesk_returns_not_configured_when_credentials_missing(
    monkeypatch,
):
    monkeypatch.setattr(settings, "zendesk_subdomain", "example")
    monkeypatch.setattr(settings, "zendesk_client_id", None)
    monkeypatch.setattr(settings, "zendesk_client_secret", None)

    service = ZendeskService(
        client=httpx.Client(
            transport=httpx.MockTransport(lambda request: oauth_response(request))
        ),
        store=TicketIdempotencyStore(":memory:"),
    )

    result = service.create_escalation_ticket(
        idempotency_key="request-999",
        customer_message="I need assistance.",
        intent="complaint",
        confidence=0.3,
        escalation_reasons=["low_confidence"],
        sources=[],
    )

    assert result["status"] == "not_configured"
    assert result["ticket_id"] is None


def test_zendesk_retries_429_using_retry_after(
    tmp_path,
    monkeypatch,
):
    configure_zendesk(monkeypatch)
    monkeypatch.setattr(settings, "zendesk_max_retries", 1)

    sleeps = []
    monkeypatch.setattr(
        "app.services.zendesk_service.time.sleep",
        lambda seconds: sleeps.append(seconds),
    )

    post_attempts = 0

    def handler(request):
        nonlocal post_attempts

        if request.url.path == "/oauth/tokens":
            return oauth_response(request)

        if request.method == "GET":
            return httpx.Response(
                200,
                json={"tickets": []},
                request=request,
            )

        post_attempts += 1

        if post_attempts == 1:
            return httpx.Response(
                429,
                headers={"Retry-After": "0"},
                json={"error": "rate_limited"},
                request=request,
            )

        return httpx.Response(
            201,
            json={"ticket": {"id": 501}},
            request=request,
        )

    service = ZendeskService(
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        store=TicketIdempotencyStore(tmp_path / "tickets.sqlite3"),
    )

    result = service.create_escalation_ticket(
        idempotency_key="retry-429",
        customer_message="I need support.",
        intent="technical_issue",
        confidence=0.4,
        escalation_reasons=["low_confidence"],
        sources=[],
    )

    assert result["status"] == "created"
    assert result["ticket_id"] == 501
    assert post_attempts == 2
    assert sleeps == [0.0]


def test_zendesk_recovers_ticket_after_500_without_duplicate(
    tmp_path,
    monkeypatch,
):
    configure_zendesk(monkeypatch)
    monkeypatch.setattr(settings, "zendesk_max_retries", 1)

    post_attempts = 0
    lookup_attempts = 0

    def handler(request):
        nonlocal post_attempts, lookup_attempts

        if request.url.path == "/oauth/tokens":
            return oauth_response(request)

        if request.method == "GET":
            lookup_attempts += 1

            if lookup_attempts == 1:
                return httpx.Response(
                    200,
                    json={"tickets": []},
                    request=request,
                )

            return httpx.Response(
                200,
                json={"tickets": [{"id": 777}]},
                request=request,
            )

        post_attempts += 1

        return httpx.Response(
            500,
            json={"error": "internal_server_error"},
            request=request,
        )

    service = ZendeskService(
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        store=TicketIdempotencyStore(tmp_path / "tickets.sqlite3"),
    )

    result = service.create_escalation_ticket(
        idempotency_key="recover-500",
        customer_message="Please help.",
        intent="technical_issue",
        confidence=0.3,
        escalation_reasons=["low_confidence"],
        sources=[],
    )

    assert result["status"] == "already_exists"
    assert result["ticket_id"] == 777
    assert post_attempts == 1
    assert lookup_attempts == 2


def test_zendesk_retries_500_when_ticket_was_not_created(
    tmp_path,
    monkeypatch,
):
    configure_zendesk(monkeypatch)
    monkeypatch.setattr(settings, "zendesk_max_retries", 1)

    monkeypatch.setattr(
        "app.services.zendesk_service.time.sleep",
        lambda seconds: None,
    )

    post_attempts = 0

    def handler(request):
        nonlocal post_attempts

        if request.url.path == "/oauth/tokens":
            return oauth_response(request)

        if request.method == "GET":
            return httpx.Response(
                200,
                json={"tickets": []},
                request=request,
            )

        post_attempts += 1

        if post_attempts == 1:
            return httpx.Response(
                500,
                json={"error": "temporary_failure"},
                request=request,
            )

        return httpx.Response(
            201,
            json={"ticket": {"id": 888}},
            request=request,
        )

    service = ZendeskService(
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        store=TicketIdempotencyStore(tmp_path / "tickets.sqlite3"),
    )

    result = service.create_escalation_ticket(
        idempotency_key="retry-500",
        customer_message="Please assist.",
        intent="complaint",
        confidence=0.4,
        escalation_reasons=["low_confidence"],
        sources=[],
    )

    assert result["status"] == "created"
    assert result["ticket_id"] == 888
    assert post_attempts == 2


def test_zendesk_recovers_ticket_after_timeout(
    tmp_path,
    monkeypatch,
):
    configure_zendesk(monkeypatch)
    monkeypatch.setattr(settings, "zendesk_max_retries", 1)

    post_attempts = 0
    ticket_created = False

    def handler(request):
        nonlocal post_attempts, ticket_created

        if request.url.path == "/oauth/tokens":
            return oauth_response(request)

        if request.method == "GET":
            tickets = [{"id": 999}] if ticket_created else []

            return httpx.Response(
                200,
                json={"tickets": tickets},
                request=request,
            )

        post_attempts += 1

        # Simulate Zendesk creating the ticket but our application
        # timing out before receiving the response.
        ticket_created = True

        raise httpx.ReadTimeout(
            "Simulated response timeout",
            request=request,
        )

    service = ZendeskService(
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        store=TicketIdempotencyStore(tmp_path / "tickets.sqlite3"),
    )

    result = service.create_escalation_ticket(
        idempotency_key="timeout-recovery",
        customer_message="I need a human agent.",
        intent="complaint",
        confidence=0.3,
        escalation_reasons=["customer_frustrated"],
        sources=[],
    )

    assert result["status"] == "already_exists"
    assert result["ticket_id"] == 999
    assert post_attempts == 1


def test_zendesk_raises_after_retry_exhaustion(
    tmp_path,
    monkeypatch,
):
    configure_zendesk(monkeypatch)
    monkeypatch.setattr(settings, "zendesk_max_retries", 1)

    monkeypatch.setattr(
        "app.services.zendesk_service.time.sleep",
        lambda seconds: None,
    )

    post_attempts = 0

    def handler(request):
        nonlocal post_attempts

        if request.url.path == "/oauth/tokens":
            return oauth_response(request)

        if request.method == "GET":
            return httpx.Response(
                200,
                json={"tickets": []},
                request=request,
            )

        post_attempts += 1

        return httpx.Response(
            429,
            headers={"Retry-After": "0"},
            json={"error": "rate_limited"},
            request=request,
        )

    database_path = tmp_path / "tickets.sqlite3"

    service = ZendeskService(
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        store=TicketIdempotencyStore(database_path),
    )

    with pytest.raises(httpx.HTTPStatusError):
        service.create_escalation_ticket(
            idempotency_key="exhaust-retries",
            customer_message="I need support.",
            intent="complaint",
            confidence=0.3,
            escalation_reasons=["low_confidence"],
            sources=[],
        )

    assert post_attempts == 2

    with sqlite3.connect(database_path) as connection:
        status = connection.execute(
            """
            SELECT status
            FROM ticket_requests
            WHERE idempotency_key = ?
            """,
            ("exhaust-retries",),
        ).fetchone()[0]

    assert status == "failed"


def test_zendesk_includes_customer_requester_details(
    tmp_path,
    monkeypatch,
):
    configure_zendesk(monkeypatch)

    def handler(request):
        if request.url.path == "/oauth/tokens":
            return oauth_response(request)

        if request.method == "GET":
            return httpx.Response(
                200,
                json={"tickets": []},
                request=request,
            )

        payload = json.loads(request.content.decode())
        requester = payload["ticket"]["requester"]

        assert requester["email"] == "customer@example.com"
        assert requester["name"] == "NexaFlow Customer"

        return httpx.Response(
            201,
            json={"ticket": {"id": 1001}},
            request=request,
        )

    service = ZendeskService(
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        store=TicketIdempotencyStore(tmp_path / "tickets.sqlite3"),
    )

    result = service.create_escalation_ticket(
        idempotency_key="requester-test",
        customer_message="I need help.",
        intent="technical_issue",
        confidence=0.4,
        escalation_reasons=["low_confidence"],
        sources=[],
        customer_email="customer@example.com",
        customer_name="NexaFlow Customer",
    )

    assert result["status"] == "created"
    assert result["ticket_id"] == 1001


def test_zendesk_does_not_invent_requester_details(
    tmp_path,
    monkeypatch,
):
    configure_zendesk(monkeypatch)

    def handler(request):
        if request.url.path == "/oauth/tokens":
            return oauth_response(request)

        if request.method == "GET":
            return httpx.Response(
                200,
                json={"tickets": []},
                request=request,
            )

        payload = json.loads(request.content.decode())

        assert "requester" not in payload["ticket"]

        return httpx.Response(
            201,
            json={"ticket": {"id": 1002}},
            request=request,
        )

    service = ZendeskService(
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        store=TicketIdempotencyStore(tmp_path / "tickets.sqlite3"),
    )

    result = service.create_escalation_ticket(
        idempotency_key="no-requester-test",
        customer_message="I need assistance.",
        intent="general_question",
        confidence=0.5,
        escalation_reasons=["manual_review"],
        sources=[],
    )

    assert result["status"] == "created"
    assert result["ticket_id"] == 1002

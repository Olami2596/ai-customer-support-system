"""Tests for the NexaFlow dashboard API client."""

from datetime import date

import httpx
import pytest

from dashboard.api_client import (
    DashboardAPIClient,
    DashboardAPIError,
)


@pytest.fixture
def client():
    return DashboardAPIClient(
        base_url="http://127.0.0.1:8000",
        api_key="test-agent-key",
    )


def test_get_analytics_sends_authentication_and_date_filters(
    client,
    monkeypatch,
):
    expected_payload = {
        "conversation_volume": 10,
        "ticket_volume": 2,
        "resolved_conversations": 7,
        "resolution_rate": 70.0,
        "escalated_conversations": 2,
        "escalation_rate": 20.0,
        "csat_responses": 5,
        "average_csat": 4.5,
        "daily_trends": [],
    }

    def mock_get(url, headers, params, timeout):
        assert url == ("http://127.0.0.1:8000/api/v1/analytics/summary")

        assert headers == {"X-Agent-API-Key": "test-agent-key"}

        assert params == {
            "start_date": "2026-12-01",
            "end_date": "2026-12-29",
        }

        return httpx.Response(
            200,
            json=expected_payload,
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(httpx, "get", mock_get)

    result = client.get_analytics(
        date(2026, 12, 1),
        date(2026, 12, 29),
    )

    assert result == expected_payload


def test_get_weekly_report_sends_selected_monday(
    client,
    monkeypatch,
):
    expected_payload = {
        "period_start": "2026-12-21",
        "period_end": "2026-12-27",
        "previous_period_start": "2026-12-14",
        "previous_period_end": "2026-12-20",
        "insights": [],
        "data_notes": [],
        "markdown_report": "# Weekly report",
    }

    def mock_get(url, headers, params, timeout):
        assert url == ("http://127.0.0.1:8000/api/v1/reports/weekly")

        assert params == {"week_start": "2026-12-21"}

        return httpx.Response(
            200,
            json=expected_payload,
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(httpx, "get", mock_get)

    result = client.get_weekly_report(date(2026, 12, 21))

    assert result == expected_payload


def test_unauthorized_response_raises_dashboard_api_error(
    client,
    monkeypatch,
):
    def mock_get(url, headers, params, timeout):
        return httpx.Response(
            401,
            json={"detail": "Invalid or missing agent credentials."},
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(httpx, "get", mock_get)

    with pytest.raises(
        DashboardAPIError,
        match="Authentication failed",
    ):
        client.get_analytics(
            date(2026, 12, 1),
            date(2026, 12, 29),
        )


def test_connection_failure_raises_dashboard_api_error(
    client,
    monkeypatch,
):
    def mock_get(url, headers, params, timeout):
        request = httpx.Request("GET", url)

        raise httpx.ConnectError(
            "Connection refused",
            request=request,
        )

    monkeypatch.setattr(httpx, "get", mock_get)

    with pytest.raises(
        DashboardAPIError,
        match="Could not connect",
    ):
        client.get_analytics(
            date(2026, 12, 1),
            date(2026, 12, 29),
        )


def test_invalid_json_response_raises_dashboard_api_error(
    client,
    monkeypatch,
):
    def mock_get(url, headers, params, timeout):
        return httpx.Response(
            200,
            content=b"not-json",
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(httpx, "get", mock_get)

    with pytest.raises(
        DashboardAPIError,
        match="invalid JSON",
    ):
        client.get_analytics(
            date(2026, 12, 1),
            date(2026, 12, 29),
        )

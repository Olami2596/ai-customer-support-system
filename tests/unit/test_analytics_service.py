import pytest

from datetime import date

from app.integrations.airtable_client import AirtableError
from app.services.analytics_service import (
    AnalyticsError,
    AnalyticsService,
)


class FakeAirtable:

    def __init__(self, conversations=None, csat=None):
        self.records = {
            "Conversations": conversations or [],
            "CSAT Responses": csat or [],
        }

    def list_records(self, table, **kwargs):
        return self.records[table]


@pytest.fixture
def analytics_service():
    conversations = [
        {
            "id": "rec1",
            "fields": {
                "created_at": "2026-12-27T10:00:00+00:00",
                "status": "resolved",
                "escalated": True,
                "zendesk_ticket_id": 101,
            },
        },
        {
            "id": "rec2",
            "fields": {
                "created_at": "2026-12-28T10:00:00+00:00",
                "status": "open",
                "escalated": True,
                "zendesk_ticket_id": 102,
            },
        },
        {
            "id": "rec3",
            "fields": {
                "created_at": "2026-12-28T12:00:00+00:00",
                "status": "closed",
                "escalated": False,
            },
        },
    ]

    csat = [
        {
            "id": "csat1",
            "fields": {
                "survey_status": "submitted",
                "rating": 5,
                "submitted_at": "2026-12-27T12:00:00+00:00",
            },
        },
        {
            "id": "csat2",
            "fields": {
                "survey_status": "submitted",
                "rating": 4,
                "submitted_at": "2026-12-28T12:00:00+00:00",
            },
        },
        {
            "id": "csat3",
            "fields": {
                "survey_status": "pending",
                "rating": 5,
                "submitted_at": "2026-12-28T13:00:00+00:00",
            },
        },
    ]

    return AnalyticsService(airtable=FakeAirtable(conversations, csat))


def test_analytics_calculates_all_metrics(analytics_service):
    result = analytics_service.get_summary()

    assert result.conversation_volume == 3
    assert result.ticket_volume == 2

    assert result.resolved_conversations == 2
    assert result.resolution_rate == 66.67

    assert result.escalated_conversations == 2
    assert result.escalation_rate == 66.67

    assert result.csat_responses == 2
    assert result.average_csat == 4.5


def test_analytics_filters_by_date(analytics_service):
    result = analytics_service.get_summary(
        start_date=date(2026, 12, 28),
        end_date=date(2026, 12, 28),
    )

    assert result.conversation_volume == 2
    assert result.ticket_volume == 1
    assert result.resolved_conversations == 1
    assert result.escalated_conversations == 1
    assert result.csat_responses == 1
    assert result.average_csat == 4.0


def test_analytics_returns_zero_rates_for_empty_data():
    service = AnalyticsService(airtable=FakeAirtable())

    result = service.get_summary()

    assert result.conversation_volume == 0
    assert result.ticket_volume == 0
    assert result.resolution_rate == 0
    assert result.escalation_rate == 0
    assert result.csat_responses == 0
    assert result.average_csat is None


def test_analytics_rejects_invalid_date_range(analytics_service):
    with pytest.raises(ValueError):
        analytics_service.get_summary(
            start_date=date(2026, 12, 29),
            end_date=date(2026, 12, 28),
        )


def test_analytics_ignores_invalid_csat_ratings():
    csat = [
        {
            "id": "1",
            "fields": {
                "survey_status": "submitted",
                "rating": 6,
                "submitted_at": "2026-12-28T10:00:00+00:00",
            },
        },
        {
            "id": "2",
            "fields": {
                "survey_status": "submitted",
                "rating": 4,
                "submitted_at": "2026-12-28T10:00:00+00:00",
            },
        },
    ]

    service = AnalyticsService(airtable=FakeAirtable(csat=csat))

    result = service.get_summary()

    assert result.csat_responses == 1
    assert result.average_csat == 4.0


def test_analytics_counts_unique_ticket_ids(analytics_service):
    analytics_service.airtable.records["Conversations"].append(
        {
            "id": "rec4",
            "fields": {
                "created_at": "2026-12-28T14:00:00+00:00",
                "status": "pending",
                "escalated": True,
                "zendesk_ticket_id": 102,
            },
        }
    )

    result = analytics_service.get_summary()

    assert result.conversation_volume == 4
    assert result.ticket_volume == 2


def test_analytics_rejects_truncated_conversation_data():
    service = AnalyticsService(airtable=FakeAirtable())

    service.MAX_RECORDS = 2

    service.airtable.records["Conversations"] = [
        {"id": "1", "fields": {}},
        {"id": "2", "fields": {}},
    ]

    with pytest.raises(AnalyticsError):
        service.get_summary()


def test_analytics_handles_airtable_failure():
    class BrokenAirtable:

        def list_records(self, table, **kwargs):
            raise AirtableError("Connection failed.")

    service = AnalyticsService(airtable=BrokenAirtable())

    with pytest.raises(AnalyticsError):
        service.get_summary()

from collections import Counter
from datetime import date

import pytest

from app.services.weekly_report_service import (
    WeeklyReportService,
)


def test_previous_completed_week_is_monday():
    start = WeeklyReportService._previous_completed_week()

    assert start.weekday() == 0


def test_build_breakdown_calculates_percentages():

    result = WeeklyReportService._build_breakdown(
        Counter(
            {
                "billing": 6,
                "technical": 3,
                "account": 1,
            }
        ),
        denominator=10,
    )

    assert result[0].name == "billing"
    assert result[0].count == 6
    assert result[0].percentage == 60.0


def test_compare_metrics():

    result = WeeklyReportService._compare_metrics(
        80.0,
        60.0,
    )

    assert result.current == 80.0
    assert result.previous == 60.0
    assert result.difference == 20.0
    assert result.percentage_change == 33.33


def test_compare_metrics_handles_zero_previous_value():

    result = WeeklyReportService._compare_metrics(
        10,
        0,
    )

    assert result.difference == 10
    assert result.percentage_change is None


def test_compare_metrics_handles_missing_values():

    result = WeeklyReportService._compare_metrics(
        None,
        4.5,
    )

    assert result.difference is None
    assert result.percentage_change is None


def test_week_start_must_be_monday():

    service = WeeklyReportService.__new__(WeeklyReportService)

    with pytest.raises(
        ValueError,
        match="week_start must be a Monday",
    ):

        service.generate_report(week_start=date(2026, 12, 29))


def test_message_intents_use_airtable_timestamp_field():

    messages = [
        {
            "fields": {
                "sender": "assistant",
                "intent": "complaint",
                "timestamp": "2026-12-29 07:06",
            }
        },
        {
            "fields": {
                "sender": "assistant",
                "intent": "general_question",
                "timestamp": "2026-12-29 07:16",
            }
        },
        {
            "fields": {
                "sender": "user",
                "intent": "billing",
                "timestamp": "2026-12-29 07:20",
            }
        },
        {
            "fields": {
                "sender": "assistant",
                "intent": "technical_issue",
                "timestamp": "2026-12-20 07:20",
            }
        },
    ]

    start = date(2026, 12, 28)
    end = date(2027, 1, 3)

    intent_counts = Counter()

    for record in messages:
        fields = record.get("fields") or {}

        if str(fields.get("sender", "")).casefold() != "assistant":
            continue

        message_date = WeeklyReportService._parse_date(fields.get("timestamp"))

        if not WeeklyReportService._in_period(
            message_date,
            start,
            end,
        ):
            continue

        intent = str(fields.get("intent") or "").strip()

        if intent:
            intent_counts[intent] += 1

    result = WeeklyReportService._build_breakdown(
        intent_counts,
        sum(intent_counts.values()),
    )

    assert len(result) == 2
    assert result[0].name == "complaint"
    assert result[0].count == 1
    assert result[0].percentage == 50.0
    assert result[1].name == "general_question"
    assert result[1].count == 1
    assert result[1].percentage == 50.0


def test_markdown_report_contains_sections():

    markdown = WeeklyReportService._build_markdown(
        date(2026, 12, 14),
        date(2026, 12, 20),
        date(2026, 12, 7),
        date(2026, 12, 13),
        type(
            "Metrics",
            (),
            {
                "conversation_volume": 10,
                "ticket_volume": 3,
                "resolution_rate": 70.0,
                "escalation_rate": 30.0,
                "average_csat": 4.5,
            },
        )(),
        type(
            "Metrics",
            (),
            {
                "conversation_volume": 8,
                "ticket_volume": 2,
                "resolution_rate": 60.0,
                "escalation_rate": 25.0,
                "average_csat": 4.2,
            },
        )(),
        {
            name: WeeklyReportService._compare_metrics(
                current,
                previous,
            )
            for name, current, previous in [
                ("conversation_volume", 10, 8),
                ("ticket_volume", 3, 2),
                ("resolution_rate", 70.0, 60.0),
                ("escalation_rate", 30.0, 25.0),
                ("average_csat", 4.5, 4.2),
            ]
        },
        [],
        [],
        [],
        ["Resolution performance improved."],
        ["Test data note."],
    )

    assert "# Weekly Customer Support Performance Report" in markdown
    assert "Operational Insights" in markdown
    assert "Resolution performance improved." in markdown

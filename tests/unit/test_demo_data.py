from datetime import datetime, timezone

from scripts.demo_data import (
    CONVERSATION_STATUSES,
    CSAT_STATUSES,
    TICKET_PRIORITIES,
    TICKET_STATUSES,
    build_demo_dataset,
    validate_batch_id,
)


def test_default_dataset_has_expected_record_counts_and_valid_options():
    data = build_demo_dataset(now=datetime(2026, 12, 29, tzinfo=timezone.utc))
    assert len(data["Conversations"]) == 150
    assert len(data["Messages"]) == 825
    assert len(data["Tickets"]) == 35
    assert len(data["CSAT Responses"]) == 60
    assert {row["status"] for row in data["Conversations"]} <= set(CONVERSATION_STATUSES)
    assert {row["priority"] for row in data["Tickets"]} <= set(TICKET_PRIORITIES)
    assert {row["status"] for row in data["Tickets"]} <= set(TICKET_STATUSES)
    assert {row["survey_status"] for row in data["CSAT Responses"]} <= set(CSAT_STATUSES)


def test_ids_and_relationships_are_consistent():
    data = build_demo_dataset(now=datetime(2026, 12, 29, tzinfo=timezone.utc))
    conversation_ids = {row["conversation_id"] for row in data["Conversations"]}
    assert len(conversation_ids) == 150
    assert all(row["conversation_id"] in conversation_ids for row in data["Messages"])
    assert all(row["conversation_id"] in conversation_ids for row in data["Tickets"])
    assert all(row["conversation_id"] in conversation_ids for row in data["CSAT Responses"])
    assert all(row["customer_email"].endswith("@example.com") for row in data["Conversations"])
    assert all(row["customer_email"].endswith("@example.com") for row in data["CSAT Responses"])
    assert all("resolved_at" in row for row in data["Conversations"] if row["status"] == "resolved")
    assert all("resolved_at" not in row for row in data["Conversations"] if row["status"] != "resolved")


def test_every_ticket_matches_escalated_conversation_and_ticket_id():
    data = build_demo_dataset(now=datetime(2026, 12, 29, tzinfo=timezone.utc))
    conversations = {row["conversation_id"]: row for row in data["Conversations"]}
    assert sum(bool(row["escalated"]) for row in data["Conversations"]) == 35
    zendesk_ids = []
    for ticket in data["Tickets"]:
        conversation = conversations[ticket["conversation_id"]]
        assert conversation["escalated"] is True
        assert conversation["zendesk_ticket_id"] == ticket["zendesk_ticket_id"]
        assert isinstance(ticket["zendesk_ticket_id"], int)
        assert ticket["zendesk_ticket_id"] >= 900000000
        zendesk_ids.append(ticket["zendesk_ticket_id"])
    assert len(zendesk_ids) == len(set(zendesk_ids))
    assert all("zendesk_ticket_id" not in row for row in data["Conversations"] if not row["escalated"])


def test_csat_rows_are_submitted_and_link_to_resolved_conversations():
    data = build_demo_dataset(now=datetime(2026, 12, 29, tzinfo=timezone.utc))
    conversations = {row["conversation_id"]: row for row in data["Conversations"]}
    assert all(row["survey_status"] == "submitted" for row in data["CSAT Responses"])
    assert all(1 <= row["rating"] <= 5 for row in data["CSAT Responses"])
    assert all(conversations[row["conversation_id"]]["status"] == "resolved" for row in data["CSAT Responses"])


def test_builder_is_deterministic_for_same_inputs():
    now = datetime(2026, 12, 29, tzinfo=timezone.utc)
    assert build_demo_dataset(now=now) == build_demo_dataset(now=now)


def test_batch_id_validation():
    assert validate_batch_id("nexaflow-demo-01") == "NEXAFLOW-DEMO-01"
    try:
        validate_batch_id("../unsafe")
    except ValueError:
        pass
    else:
        raise AssertionError("Unsafe batch ID should be rejected")


def test_optional_date_and_number_fields_are_never_blank():
    data = build_demo_dataset(now=datetime(2026, 12, 29, tzinfo=timezone.utc))
    date_fields = {
        "Conversations": ("created_at", "updated_at", "resolved_at"),
        "Messages": ("timestamp",),
        "Tickets": ("created_at",),
        "CSAT Responses": ("submitted_at", "sent_at"),
    }
    number_fields = {
        "Conversations": ("zendesk_ticket_id",),
        "Tickets": ("zendesk_ticket_id", "rating"),
        "CSAT Responses": ("rating",),
    }
    for table, rows in data.items():
        for row in rows:
            for field in date_fields.get(table, ()):
                assert field not in row or row[field] not in (None, "")
            for field in number_fields.get(table, ()):
                assert field not in row or (isinstance(row[field], (int, float)) and not isinstance(row[field], bool))

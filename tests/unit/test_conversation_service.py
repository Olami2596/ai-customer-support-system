from datetime import datetime, timezone

import pytest

from app.services.conversation_service import (
    ConversationError,
    ConversationService,
)


class FakeAirtable:

    def __init__(self):
        self.records = {
            "Conversations": [],
            "Messages": [],
        }
        self.counter = 0

    def create_record(self, table, fields):
        self.counter += 1

        record = {
            "id": f"rec{self.counter}",
            "fields": fields.copy(),
        }

        self.records[table].append(record)
        return record

    def list_records(
        self,
        table,
        formula=None,
        max_records=100,
        sort_field=None,
        sort_direction="asc",
    ):
        records = self.records[table]

        if formula and "conversation_id" in formula:
            conversation_id = formula.split("'")[1]

            records = [
                record
                for record in records
                if record["fields"].get("conversation_id") == conversation_id
            ]

        if sort_field:
            records = sorted(
                records,
                key=lambda record: record["fields"].get(sort_field, ""),
                reverse=sort_direction == "desc",
            )

        return records[:max_records]

    def update_record(self, table, record_id, fields):
        for record in self.records[table]:
            if record["id"] == record_id:
                record["fields"].update(fields)
                return record

        raise ValueError("Record not found.")


def test_create_conversation():
    airtable = FakeAirtable()
    service = ConversationService(airtable=airtable)

    conversation = service.create_conversation(
        customer_email="customer@example.com",
        customer_name="Test Customer",
    )

    assert conversation["conversation_id"]
    assert conversation["customer_email"] == "customer@example.com"
    assert conversation["status"] == "open"


def test_save_customer_and_assistant_messages():
    airtable = FakeAirtable()
    service = ConversationService(airtable=airtable)

    conversation = service.create_conversation(
        customer_email="customer@example.com",
    )

    customer_message = service.save_message(
        conversation_id=conversation["conversation_id"],
        sender="customer",
        content="What does the Professional plan cost?",
    )

    assistant_message = service.save_message(
        conversation_id=conversation["conversation_id"],
        sender="assistant",
        content="It costs $49 per month.",
        intent="general_question",
    )

    assert customer_message["sender"] == "customer"
    assert assistant_message["sender"] == "assistant"
    assert len(airtable.records["Messages"]) == 2


def test_get_history_returns_messages_in_chronological_order():
    airtable = FakeAirtable()
    service = ConversationService(airtable=airtable)

    conversation = service.create_conversation()

    conversation_id = conversation["conversation_id"]

    service.save_message(
        conversation_id=conversation_id,
        sender="customer",
        content="Hello.",
    )

    service.save_message(
        conversation_id=conversation_id,
        sender="assistant",
        content="Hello! How can I help?",
    )

    history = service.get_history(conversation_id)

    assert len(history) == 2
    assert history[0]["sender"] == "customer"
    assert history[1]["sender"] == "assistant"


def test_customer_cannot_access_another_customers_conversation():
    airtable = FakeAirtable()
    service = ConversationService(airtable=airtable)

    conversation = service.create_conversation(
        customer_email="first@example.com",
    )

    with pytest.raises(ConversationError):
        service.get_conversation(
            conversation["conversation_id"],
            customer_email="second@example.com",
        )


def test_conversation_status_can_be_updated():
    airtable = FakeAirtable()
    service = ConversationService(airtable=airtable)

    conversation = service.create_conversation()

    updated = service.update_status(
        conversation["conversation_id"],
        "resolved",
    )

    assert updated["status"] == "resolved"
    assert updated["resolved_at"] is not None


def test_resolved_conversation_rejects_new_messages():
    airtable = FakeAirtable()
    service = ConversationService(airtable=airtable)

    conversation = service.create_conversation()

    service.update_status(
        conversation["conversation_id"],
        "resolved",
    )

    with pytest.raises(ConversationError):
        service.save_message(
            conversation_id=conversation["conversation_id"],
            sender="customer",
            content="I have another question.",
        )


def test_invalid_conversation_status_is_rejected():
    airtable = FakeAirtable()
    service = ConversationService(airtable=airtable)

    conversation = service.create_conversation()

    with pytest.raises(ConversationError):
        service.update_status(
            conversation["conversation_id"],
            "invalid_status",
        )


def test_resolving_conversation_triggers_csat_once():
    airtable = FakeAirtable()

    class FakeCSATService:
        def __init__(self):
            self.calls = []

        def issue_survey(self, conversation):
            self.calls.append(conversation["conversation_id"])

            return {
                "status": "sent",
                "survey_id": "survey-123",
            }

    csat = FakeCSATService()

    service = ConversationService(
        airtable=airtable,
        csat_service=csat,
    )

    conversation = service.create_conversation()

    first = service.update_status(
        conversation["conversation_id"],
        "resolved",
    )

    second = service.update_status(
        conversation["conversation_id"],
        "resolved",
    )

    assert first["csat_survey"]["status"] == "sent"
    assert second["status"] == "resolved"

    assert len(csat.calls) == 1


def test_csat_failure_does_not_prevent_resolution():
    airtable = FakeAirtable()

    class FailingCSATService:
        def issue_survey(self, conversation):
            raise RuntimeError("Email provider unavailable")

    service = ConversationService(
        airtable=airtable,
        csat_service=FailingCSATService(),
    )

    conversation = service.create_conversation()

    result = service.update_status(
        conversation["conversation_id"],
        "resolved",
    )

    assert result["status"] == "resolved"
    assert result["csat_survey"]["status"] == "failed"


def test_csat_is_not_triggered_for_pending_status():
    airtable = FakeAirtable()

    class FakeCSATService:
        def __init__(self):
            self.calls = 0

        def issue_survey(self, conversation):
            self.calls += 1
            return {"status": "sent"}

    csat = FakeCSATService()

    service = ConversationService(
        airtable=airtable,
        csat_service=csat,
    )

    conversation = service.create_conversation()

    result = service.update_status(
        conversation["conversation_id"],
        "pending",
    )

    assert result["status"] == "pending"
    assert csat.calls == 0

import pytest

from app.schemas.support import (
    SupportChatRequest,
    SupportChatResponse,
)
from app.schemas.classification import IntentCategory
from app.services.conversation_service import (
    ConversationError,
    ConversationService,
)
from app.services.support_service import (
    SupportService,
    SupportServiceError,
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


def make_response():
    return SupportChatResponse(
        status="answered",
        message="The Professional plan costs $49 per month.",
        intent=IntentCategory("general_question"),
        confidence=0.95,
        llm_provider="gemini",
    )


def make_service():
    airtable = FakeAirtable()
    conversation_service = ConversationService(airtable=airtable)

    service = SupportService.__new__(SupportService)
    service.conversation_service = conversation_service

    captured_history = []

    def fake_process_message(request, conversation_history=None):
        captured_history.append(conversation_history or [])
        return make_response()

    service._process_message = fake_process_message

    return service, airtable, captured_history


def test_new_conversation_is_created_and_persisted():
    service, airtable, captured_history = make_service()

    response = service.handle_message(
        SupportChatRequest(
            message="What does the Professional plan cost?",
            customer_email="customer@example.com",
        )
    )

    assert response.conversation_id
    assert len(airtable.records["Conversations"]) == 1
    assert len(airtable.records["Messages"]) == 2

    assert captured_history[0] == []


def test_follow_up_reuses_previous_conversation_history():
    service, airtable, captured_history = make_service()

    first_response = service.handle_message(
        SupportChatRequest(
            message="What does the Professional plan cost?",
            customer_email="customer@example.com",
        )
    )

    second_response = service.handle_message(
        SupportChatRequest(
            message="Does that plan include priority support?",
            customer_email="customer@example.com",
            conversation_id=first_response.conversation_id,
        )
    )

    assert second_response.conversation_id == first_response.conversation_id

    assert len(airtable.records["Conversations"]) == 1
    assert len(airtable.records["Messages"]) == 4

    assert len(captured_history[0]) == 0
    assert len(captured_history[1]) == 2

    assert captured_history[1][0]["sender"] == "customer"
    assert captured_history[1][0]["content"] == (
        "What does the Professional plan cost?"
    )

    assert captured_history[1][1]["sender"] == "assistant"


def test_customer_cannot_reuse_another_customers_conversation():
    service, airtable, captured_history = make_service()

    first_response = service.handle_message(
        SupportChatRequest(
            message="What does the Professional plan cost?",
            customer_email="first@example.com",
        )
    )

    with pytest.raises(SupportServiceError):
        service.handle_message(
            SupportChatRequest(
                message="Continue our conversation.",
                customer_email="second@example.com",
                conversation_id=first_response.conversation_id,
            )
        )

    # The unauthorized message must not be processed or saved.
    assert len(airtable.records["Messages"]) == 2
    assert len(captured_history) == 1


def test_existing_conversation_requires_customer_email():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        SupportChatRequest(
            message="Continue our conversation.",
            conversation_id="existing-conversation-id",
        )


def test_follow_up_retrieval_query_includes_conversation_context():
    issues = [
        {
            "issue_key": "I1",
            "intent": IntentCategory("general_question"),
            "issue_description": "Customer asks about the price.",
            "search_query": "Can you repeat that price?",
        }
    ]

    history = [
        {
            "sender": "customer",
            "content": "What does the Professional plan cost?",
        },
        {
            "sender": "assistant",
            "content": "It costs $49 per month.",
        },
    ]

    contextualized = SupportService._contextualize_issue_queries(
        issues,
        history,
    )

    query = contextualized[0]["search_query"]

    assert "Professional plan" in query
    assert "Can you repeat that price?" in query

    # Confirm the original issue was not modified.
    assert issues[0]["search_query"] == "Can you repeat that price?"

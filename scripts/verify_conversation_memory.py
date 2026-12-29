from app.schemas.support import SupportChatRequest
from app.services.conversation_service import ConversationService
from app.services.support_service import SupportService


class DisabledZendesk:
    """
    Prevents this test from creating real Zendesk tickets.
    All other integrations remain live.
    """

    def create_escalation_ticket(self, **kwargs):
        return {
            "status": "not_configured",
            "ticket_id": None,
        }


def main():
    customer_email = "airtable-memory-test@nexaflow.example"

    conversation_service = ConversationService()

    service = SupportService(
        conversation_service=conversation_service,
        zendesk=DisabledZendesk(),
    )

    print("\n1. Sending the first customer message...")

    first_response = service.handle_message(
        SupportChatRequest(
            message="What does the NexaFlow Professional plan cost?",
            customer_email=customer_email,
            customer_name="Conversation Memory Test",
        )
    )

    conversation_id = first_response.conversation_id

    if not conversation_id:
        raise RuntimeError("The first response did not return a conversation ID.")

    print(f"Conversation ID: {conversation_id}")
    print(f"Status: {first_response.status}")
    print(f"Response: {first_response.message}")

    print("\n2. Sending a contextual follow-up...")

    second_response = service.handle_message(
        SupportChatRequest(
            message="Can you repeat that monthly price?",
            customer_email=customer_email,
            conversation_id=conversation_id,
        )
    )

    print(f"Conversation ID: {second_response.conversation_id}")
    print(f"Status: {second_response.status}")
    print(f"Response: {second_response.message}")

    assert second_response.conversation_id == conversation_id

    print("\n3. Retrieving persisted conversation history...")

    history = conversation_service.get_history(
        conversation_id,
        customer_email=customer_email,
    )

    for message in history:
        print(f"{message['sender'].upper()}: " f"{message['content']}")

    assert len(history) == 4

    assert history[0]["sender"] == "customer"
    assert history[1]["sender"] == "assistant"
    assert history[2]["sender"] == "customer"
    assert history[3]["sender"] == "assistant"

    print("\n" + "=" * 55)
    print("LIVE CONVERSATION MEMORY TEST COMPLETED")
    print("Conversation persistence: SUCCESS")
    print("Conversation continuity: SUCCESS")
    print("Message history retrieval: SUCCESS")
    print("=" * 55)


if __name__ == "__main__":
    main()

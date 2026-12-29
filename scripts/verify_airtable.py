import logging

from app.integrations.airtable_client import AirtableClient, AirtableError
from app.services.conversation_service import (
    ConversationError,
    ConversationService,
)

logging.basicConfig(level=logging.INFO)


def main():
    airtable = AirtableClient()

    if not airtable.configured:
        print("ERROR: Airtable is not configured.")
        print("Check AIRTABLE_API_KEY and AIRTABLE_BASE_ID in your .env file.")
        return

    service = ConversationService(airtable=airtable)

    try:
        print("\n1. Creating a test conversation...")

        conversation = service.create_conversation(
            customer_email="airtable-test@nexaflow.example",
            customer_name="Airtable Integration Test",
        )

        conversation_id = conversation["conversation_id"]

        print(f"SUCCESS: Conversation created: {conversation_id}")

        print("\n2. Saving a customer message...")

        service.save_message(
            conversation_id=conversation_id,
            sender="customer",
            content="This is an Airtable integration test.",
        )

        print("SUCCESS: Customer message saved.")

        print("\n3. Saving an assistant message...")

        service.save_message(
            conversation_id=conversation_id,
            sender="assistant",
            content="Your Airtable integration is working.",
            intent="general_question",
        )

        print("SUCCESS: Assistant message saved.")

        print("\n4. Retrieving conversation history...")

        history = service.get_history(conversation_id)

        print(f"SUCCESS: Retrieved {len(history)} messages.")

        for message in history:
            print(f"  {message['sender']}: {message['content']}")

        assert len(history) == 2
        assert history[0]["sender"] == "customer"
        assert history[1]["sender"] == "assistant"

        print("\n5. Updating conversation status...")

        updated = service.update_status(
            conversation_id,
            "pending",
        )

        assert updated["status"] == "pending"

        print("SUCCESS: Conversation status updated.")

        print("\n" + "=" * 50)
        print("AIRTABLE INTEGRATION TEST PASSED")
        print(f"Conversation ID: {conversation_id}")
        print("Messages created: 2")
        print("Final status: pending")
        print("=" * 50)

    except (AirtableError, ConversationError) as exc:
        print(f"\nINTEGRATION TEST FAILED: {exc}")

    finally:
        airtable.client.close()


if __name__ == "__main__":
    main()

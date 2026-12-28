from app.services.zendesk_service import ZendeskService

# Reuse this key whenever you rerun this integration test.
# It prevents the test from creating duplicate tickets.
TEST_IDEMPOTENCY_KEY = "nexaflow-phase3-zendesk-live-test-20261228"


def main():
    service = ZendeskService()

    if not service.configured:
        raise RuntimeError("Zendesk is not configured. Check your local .env settings.")

    try:
        print("=" * 60)
        print("NEXAFLOW ZENDESK LIVE INTEGRATION TEST")
        print("=" * 60)

        print("\nStep 1: Creating or retrieving the test ticket...")

        ticket_data = {
            "idempotency_key": TEST_IDEMPOTENCY_KEY,
            "customer_message": (
                "INTEGRATION TEST ONLY: This is a test escalation "
                "created while validating the NexaFlow AI Customer "
                "Support Automation System. No real customer issue "
                "is being reported. Please disregard this test ticket."
            ),
            "intent": "technical_issue",
            "confidence": 0.42,
            "escalation_reasons": [
                "integration_test",
                "phase_3_verification",
            ],
            "sources": [
                {
                    "citation_id": "TEST-S1",
                    "source_filename": "integration_test.txt",
                    "section_title": "Zendesk Integration Test",
                    "question_id": None,
                    "score": 0.85,
                    "text": (
                        "Synthetic evidence used exclusively "
                        "for integration testing."
                    ),
                }
            ],
            "customer_email": None,
            "customer_name": "NexaFlow Integration Test",
        }

        first_result = service.create_escalation_ticket(**ticket_data)

        print("\nFIRST REQUEST")
        print("Status:", first_result.get("status"))
        print("Ticket ID:", first_result.get("ticket_id"))

        if first_result.get("status") not in (
            "created",
            "already_exists",
        ):
            raise RuntimeError(
                "Zendesk ticket creation was not confirmed. " f"Result: {first_result}"
            )

        ticket_id = first_result.get("ticket_id")

        if ticket_id is None:
            raise RuntimeError("Zendesk did not return a ticket ID.")

        print("\nStep 2: Testing duplicate prevention...")

        second_result = service.create_escalation_ticket(**ticket_data)

        print("\nSECOND REQUEST")
        print("Status:", second_result.get("status"))
        print("Ticket ID:", second_result.get("ticket_id"))

        if second_result.get("ticket_id") != ticket_id:
            raise AssertionError(
                "The second request did not return the original ticket ID."
            )

        if second_result.get("status") not in (
            "already_exists",
            "created",
        ):
            raise AssertionError(
                "Unexpected duplicate-request result: " f"{second_result}"
            )

        print("\n" + "=" * 60)
        print("ZENDESK LIVE INTEGRATION TEST: SUCCESS")
        print("=" * 60)

        print("Ticket ID:", ticket_id)
        print("Ticket creation: VERIFIED")
        print("Duplicate prevention: VERIFIED")
        print("OAuth authentication: VERIFIED")

        print(
            "\nOpen your Zendesk agent workspace to inspect "
            "the integration-test ticket."
        )

    finally:
        service.client.close()


if __name__ == "__main__":
    main()

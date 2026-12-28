from app.schemas.support import SupportChatRequest
from app.services.support_service import SupportService


class DryRunZendesk:
    """Prevents this test from creating real Zendesk tickets."""

    def create_escalation_ticket(self, **kwargs):
        print("\nDRY-RUN ZENDESK HANDOFF")
        print("Escalation reasons:", kwargs.get("escalation_reasons"))
        print("Intent:", kwargs.get("intent"))

        return {
            "status": "not_configured",
            "ticket_id": None,
        }


def main():
    service = SupportService(zendesk=DryRunZendesk())

    try:
        request = SupportChatRequest(
            message=("What does the NexaFlow Professional plan cost " "per month?"),
            customer_name="NexaFlow Live Integration Test",
        )

        print("=" * 60)
        print("LIVE AI CUSTOMER SUPPORT WORKFLOW TEST")
        print("=" * 60)

        result = service.handle_message(request)

        print("\nWORKFLOW RESULT")
        print("Status:", result.status)
        print("Intent:", result.intent.value)
        print("Confidence:", result.confidence)
        print("LLM provider:", result.llm_provider)

        print("\nCUSTOMER RESPONSE")
        print(result.message)

        print("\nSOURCE REFERENCES")

        for source in result.sources:
            print(
                source.citation_id,
                source.source_filename,
                source.section_title,
                source.relevance_score,
            )

        print("\nESCALATION REASONS:", result.escalation_reasons)

        if result.status != "answered":
            raise RuntimeError(
                "The live workflow did not produce an automated answer. "
                "Inspect the retrieval and escalation output above."
            )

        if not result.sources:
            raise RuntimeError("No source citations were returned.")

        if not result.llm_provider:
            raise RuntimeError("No LLM provider was recorded.")

        print("\nLIVE SUPPORT WORKFLOW: SUCCESS")

    finally:
      zendesk_client = getattr(service.zendesk, "client", None)

      if zendesk_client is not None:
          zendesk_client.close()


if __name__ == "__main__":
    main()

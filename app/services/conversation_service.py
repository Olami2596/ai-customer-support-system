import logging
import uuid
from datetime import datetime, timezone

from app.core.config import settings
from app.integrations.airtable_client import (
    AirtableClient,
    AirtableError,
)

logger = logging.getLogger(__name__)


class ConversationError(Exception):
    pass


class ConversationNotFoundError(ConversationError):
    pass


class ConversationService:

    CONVERSATIONS = "Conversations"
    MESSAGES = "Messages"

    def __init__(self, airtable=None, csat_service=None):
        self.airtable = airtable or AirtableClient()
        self.csat_service = csat_service

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _escape_formula(value: str) -> str:
        return value.replace("\\", "\\\\").replace("'", "\\'")

    def create_conversation(
        self,
        *,
        customer_email: str | None = None,
        customer_name: str | None = None,
        customer_id: str | None = None,
    ) -> dict:

        conversation_id = str(uuid.uuid4())
        now = self._now()

        fields = {
            "conversation_id": conversation_id,
            "customer_id": customer_id or "",
            "customer_email": customer_email or "",
            "customer_name": customer_name or "",
            "status": "open",
            "created_at": now,
            "updated_at": now,
        }

        try:
            record = self.airtable.create_record(
                self.CONVERSATIONS,
                fields,
            )

            return {
                "record_id": record["id"],
                **record["fields"],
            }

        except AirtableError as exc:
            raise ConversationError("Unable to create the conversation.") from exc

    def get_conversation(
        self,
        conversation_id: str,
        *,
        customer_email: str | None = None,
    ) -> dict | None:

        escaped_id = self._escape_formula(conversation_id)
        formula = f"{{conversation_id}}='{escaped_id}'"

        try:
            records = self.airtable.list_records(
                self.CONVERSATIONS,
                formula=formula,
                max_records=2,
            )

            if not records:
                return None

            if len(records) > 1:
                raise ConversationError("Duplicate conversation identifiers detected.")

            fields = records[0].get("fields", {})
            stored_email = fields.get("customer_email") or ""

            if customer_email and stored_email.casefold() != customer_email.casefold():
                raise ConversationError(
                    "Conversation does not belong to this customer."
                )

            return {
                "record_id": records[0]["id"],
                **fields,
            }

        except AirtableError as exc:
            raise ConversationError("Unable to retrieve the conversation.") from exc

    def save_message(
        self,
        *,
        conversation_id: str,
        sender: str,
        content: str,
        intent: str | None = None,
        customer_email: str | None = None,
    ) -> dict:

        conversation = self.get_conversation(
            conversation_id,
            customer_email=customer_email,
        )

        if not conversation:
            raise ConversationError("Conversation was not found.")

        if conversation.get("status") in ("resolved", "closed"):
            raise ConversationError(
                "Cannot append messages to a resolved or closed conversation."
            )

        message_id = str(uuid.uuid4())
        now = self._now()

        fields = {
            "message_id": message_id,
            "conversation_id": conversation_id,
            "sender": sender,
            "content": content,
            "intent": intent or "",
            "timestamp": now,
        }

        try:
            record = self.airtable.create_record(
                self.MESSAGES,
                fields,
            )

            self.airtable.update_record(
                self.CONVERSATIONS,
                conversation["record_id"],
                {"updated_at": now},
            )

            return {
                "record_id": record["id"],
                **record["fields"],
            }

        except AirtableError as exc:
            raise ConversationError("Unable to save the conversation message.") from exc

    def get_history(
        self,
        conversation_id: str,
        *,
        customer_email: str | None = None,
    ) -> list[dict]:

        conversation = self.get_conversation(
            conversation_id,
            customer_email=customer_email,
        )

        if not conversation:
            raise ConversationError("Conversation was not found.")

        escaped_id = self._escape_formula(conversation_id)
        formula = f"{{conversation_id}}='{escaped_id}'"

        max_messages = max(
            2,
            settings.max_conversation_turns * 2,
        )

        try:
            records = self.airtable.list_records(
                self.MESSAGES,
                formula=formula,
                max_records=max_messages,
                sort_field="timestamp",
                sort_direction="desc",
            )

            messages = [
                {
                    "message_id": record["fields"].get("message_id"),
                    "conversation_id": conversation_id,
                    "sender": record["fields"].get("sender"),
                    "content": record["fields"].get("content", ""),
                    "intent": record["fields"].get("intent"),
                    "timestamp": record["fields"].get("timestamp"),
                }
                for record in records
            ]

            messages.sort(key=lambda message: message.get("timestamp") or "")

            return messages

        except AirtableError as exc:
            raise ConversationError("Unable to retrieve conversation history.") from exc

    def update_analytics_fields(
        self,
        conversation_id: str,
        fields: dict,
    ) -> dict:
        allowed_fields = {
            "intent",
            "escalated",
            "escalation_reasons",
            "zendesk_ticket_id",
            "zendesk_ticket_status",
        }

        if not fields or not set(fields).issubset(allowed_fields):
            raise ConversationError("Invalid conversation analytics fields.")

        conversation = self.get_conversation(conversation_id)

        if not conversation:
            raise ConversationNotFoundError("Conversation was not found.")

        try:
            updated = self.airtable.update_record(
                self.CONVERSATIONS,
                conversation["record_id"],
                fields,
            )

            return {
                "record_id": updated["id"],
                **updated.get("fields", {}),
            }

        except AirtableError as exc:
            raise ConversationError("Unable to update conversation analytics.") from exc

    def update_status(
        self,
        conversation_id: str,
        status: str,
    ) -> dict:

        allowed = {"open", "pending", "resolved", "closed"}

        if status not in allowed:
            raise ConversationError("Invalid conversation status.")

        conversation = self.get_conversation(conversation_id)

        if not conversation:
            raise ConversationNotFoundError("Conversation was not found.")

        previous_status = conversation.get("status")

        now = self._now()

        fields = {
            "status": status,
            "updated_at": now,
        }

        if status == "resolved":
            fields["resolved_at"] = now

        elif status == "open":
            fields["resolved_at"] = ""

        try:
            updated = self.airtable.update_record(
                self.CONVERSATIONS,
                conversation["record_id"],
                fields,
            )

            result = {
                "record_id": updated["id"],
                **updated["fields"],
            }

        except AirtableError as exc:
            raise ConversationError("Unable to update conversation status.") from exc

        # Trigger CSAT only when the conversation genuinely
        # transitions from another status to resolved.
        if status == "resolved" and previous_status != "resolved":

            try:
                from app.services.csat_service import CSATService

                csat_service = self.csat_service

                if csat_service is None:
                    csat_service = CSATService(airtable=self.airtable)

                result["csat_survey"] = csat_service.issue_survey(result)

            except Exception:
                # CSAT failures must never undo a successful
                # conversation status update.
                logger.exception(
                    "Conversation resolved, but CSAT survey processing failed."
                )

                result["csat_survey"] = {
                    "status": "failed",
                    "message": ("Conversation resolved; " "survey processing failed."),
                }

        return result

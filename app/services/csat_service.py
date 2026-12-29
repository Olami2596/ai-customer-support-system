import logging
import math
import threading
import uuid

from datetime import datetime, timezone
from html import escape
from urllib.parse import urlencode

from app.core.config import settings
from app.integrations.airtable_client import (
    AirtableClient,
    AirtableError,
)
from app.integrations.resend_client import (
    ResendClient,
    ResendError,
)
from app.integrations.demo_clients import get_demo_resend_client
from app.services.csat_token_service import (
    CSATTokenError,
    CSATTokenService,
)

logger = logging.getLogger(__name__)

_submission_locks = {}
_submission_locks_guard = threading.Lock()


def _submission_lock(survey_id: str):
    with _submission_locks_guard:
        return _submission_locks.setdefault(
            survey_id,
            threading.Lock(),
        )


class CSATError(Exception):
    pass


class CSATService:

    TABLE = "CSAT Responses"
    SUMMARY_MAX_RECORDS = 100000

    def __init__(
        self,
        airtable=None,
        resend=None,
        token_service=None,
    ):
        self.airtable = airtable or AirtableClient()
        self.resend = resend or (
            get_demo_resend_client() if settings.demo_mode else ResendClient()
        )
        self.tokens = token_service or CSATTokenService()

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _escape_formula(value: str) -> str:
        return value.replace("\\", "\\\\").replace("'", "\\'")

    def _find_survey(self, conversation_id: str) -> dict | None:
        formula = f"{{conversation_id}}=" f"'{self._escape_formula(conversation_id)}'"

        try:
            records = self.airtable.list_records(
                self.TABLE,
                formula=formula,
                max_records=2,
            )

            if len(records) > 1:
                raise CSATError("Multiple CSAT surveys exist for this conversation.")

            if not records:
                return None

            return {
                "record_id": records[0]["id"],
                **records[0].get("fields", {}),
            }

        except AirtableError as exc:
            raise CSATError("Unable to retrieve the CSAT survey.") from exc

    def _update_survey(self, survey: dict, fields: dict) -> dict:
        try:
            updated = self.airtable.update_record(
                self.TABLE,
                survey["record_id"],
                fields,
            )

            return {
                "record_id": updated["id"],
                **updated.get("fields", {}),
            }

        except AirtableError as exc:
            raise CSATError("Unable to update the CSAT survey.") from exc

    def issue_survey(self, conversation: dict) -> dict:

        conversation_id = conversation.get("conversation_id")
        customer_email = conversation.get("customer_email")

        if not conversation_id or not customer_email:
            raise CSATError("A conversation ID and customer email are required.")

        if conversation.get("status") != "resolved":
            raise CSATError(
                "A CSAT survey can only be issued for a resolved conversation."
            )

        existing = self._find_survey(conversation_id)

        if existing:
            survey = existing
            current_status = survey.get("survey_status")

            if current_status in ("sent", "submitted"):
                return {
                    "status": current_status,
                    "survey_id": survey.get("survey_id"),
                    "message": "A survey has already been issued.",
                }

            if current_status in (
                "sending",
                "delivery_unknown",
            ):
                return {
                    "status": current_status,
                    "survey_id": survey.get("survey_id"),
                    "message": (
                        "Delivery requires manual verification. "
                        "The email will not be sent again automatically."
                    ),
                }

            if current_status not in ("pending", "failed"):
                raise CSATError("The survey is in an unsupported state.")

        else:
            survey_id = str(uuid.uuid4())

            try:
                record = self.airtable.create_record(
                    self.TABLE,
                    {
                        "survey_id": survey_id,
                        "conversation_id": conversation_id,
                        "customer_email": customer_email,
                        "survey_status": "pending",
                    },
                )

                survey = {
                    "record_id": record["id"],
                    **record.get("fields", {}),
                }

            except AirtableError as exc:
                raise CSATError("Unable to create the CSAT survey record.") from exc

        if not survey.get("survey_id"):
            raise CSATError("The survey identifier is missing.")

        # Development mode must only send to the configured test recipient.
        if not settings.demo_mode and settings.email_mode.casefold() == "development":
            test_email = settings.resend_test_email

            if not test_email or customer_email.casefold() != test_email.casefold():
                return {
                    "status": "pending",
                    "survey_id": survey["survey_id"],
                    "message": (
                        "Survey recorded but not sent. "
                        "Development mode only permits delivery "
                        "to RESEND_TEST_EMAIL."
                    ),
                }

        try:
            token = self.tokens.generate(
                conversation_id=conversation_id,
                survey_id=survey["survey_id"],
            )
        except CSATTokenError as exc:
            raise CSATError("Unable to generate the CSAT survey token.") from exc

        query = urlencode({"token": token})

        survey_url = f"{settings.app_base_url.rstrip('/')}" f"/api/v1/csat/form?{query}"

        safe_url = escape(survey_url, quote=True)
        safe_name = escape(conversation.get("customer_name") or "there")

        html = f"""
        <html>
          <body>
            <h2>How was your NexaFlow support experience?</h2>
            <p>Hello {safe_name},</p>
            <p>
              Your support conversation has been resolved.
              We would appreciate a moment of your time to rate
              your experience.
            </p>
            <p>
              <a href="{safe_url}">
                Rate your support experience
              </a>
            </p>
            <p>
              This survey link expires in
              {settings.csat_token_expiry_hours} hours.
            </p>
            <p>Thank you,<br>NexaFlow Support Team</p>
          </body>
        </html>
        """

        # Persist the sending state BEFORE contacting Resend.
        # If this update fails, do not send the email.
        survey = self._update_survey(
            survey,
            {"survey_status": "sending"},
        )

        try:
            self.resend.send_email(
                recipient=customer_email,
                subject="How was your NexaFlow support experience?",
                html=html,
            )

        except ResendError as exc:
            new_status = "delivery_unknown" if exc.delivery_uncertain else "failed"

            try:
                self._update_survey(
                    survey,
                    {"survey_status": new_status},
                )
            except CSATError:
                logger.exception("Unable to persist the CSAT delivery outcome.")

            raise CSATError(
                (
                    "Email delivery outcome is uncertain. "
                    "Verify delivery before taking further action."
                )
                if exc.delivery_uncertain
                else (
                    "Resend rejected the email. "
                    "The survey can be safely reviewed for a retry."
                )
            ) from exc

        except Exception as exc:
            # Unknown client failures are treated conservatively.
            try:
                self._update_survey(
                    survey,
                    {"survey_status": "delivery_unknown"},
                )
            except CSATError:
                logger.exception("Unable to persist the uncertain delivery state.")

            raise CSATError(
                "Unexpected email error. Delivery outcome is uncertain."
            ) from exc

        # Resend accepted the email. If Airtable fails here,
        # retain a conservative state rather than resending.
        try:
            self._update_survey(
                survey,
                {
                    "survey_status": "sent",
                    "sent_at": self._now(),
                },
            )

        except CSATError:
            try:
                self._update_survey(
                    survey,
                    {"survey_status": "delivery_unknown"},
                )
            except CSATError:
                logger.exception("Unable to record the uncertain CSAT delivery state.")

            raise CSATError(
                "Resend accepted the email, but Airtable could not "
                "confirm the survey status. Verify before retrying."
            )

        return {
            "status": "sent",
            "survey_id": survey["survey_id"],
            "message": "CSAT survey sent successfully.",
        }

    def submit_response(
        self,
        *,
        token: str,
        rating: int,
        feedback: str | None = None,
    ) -> dict:

        if (
            isinstance(rating, bool)
            or not isinstance(rating, int)
            or not 1 <= rating <= 5
        ):
            raise CSATError("Rating must be an integer between 1 and 5.")

        if feedback is not None and (
            not isinstance(feedback, str) or len(feedback) > 3000
        ):
            raise CSATError("Feedback must not exceed 3000 characters.")

        try:
            payload = self.tokens.verify(token)
        except CSATTokenError as exc:
            raise CSATError(str(exc)) from exc

        survey_id = payload["survey_id"]

        # Serializes submissions within this Python process.
        with _submission_lock(survey_id):

            survey = self._find_survey(payload["conversation_id"])

            if not survey or survey.get("survey_id") != survey_id:
                raise CSATError("CSAT survey was not found.")

            if survey.get("survey_status") == "submitted":
                raise CSATError("This survey has already been submitted.")

            if survey.get("survey_status") != "sent":
                raise CSATError("This survey is not available for submission.")

            self._update_survey(
                survey,
                {
                    "rating": rating,
                    "feedback": feedback or "",
                    "submitted_at": self._now(),
                    "survey_status": "submitted",
                },
            )

        return {
            "status": "submitted",
            "message": "Thank you for your feedback.",
        }

    def get_summary(self) -> dict:

        try:
            records = self.airtable.list_records(
                self.TABLE,
                max_records=self.SUMMARY_MAX_RECORDS,
            )

            # Do not silently present an incomplete average.
            if len(records) >= self.SUMMARY_MAX_RECORDS:
                raise CSATError(
                    "CSAT summary exceeds the retrieval limit. "
                    "Use paginated aggregation before reporting."
                )

            ratings = []

            for record in records:
                fields = record.get("fields", {})

                if fields.get("survey_status") != "submitted":
                    continue

                rating = fields.get("rating")

                if (
                    isinstance(rating, (int, float))
                    and not isinstance(rating, bool)
                    and math.isfinite(rating)
                    and 1 <= rating <= 5
                ):
                    ratings.append(float(rating))

            average = round(sum(ratings) / len(ratings), 2) if ratings else None

            return {
                "total_responses": len(ratings),
                "average_rating": average,
            }

        except AirtableError as exc:
            raise CSATError("Unable to calculate the CSAT summary.") from exc

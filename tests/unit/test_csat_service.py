import pytest

from app.core.config import settings
from app.integrations.resend_client import ResendError
from app.services.csat_service import CSATError, CSATService
from app.services.csat_token_service import CSATTokenService


class FakeAirtable:

    def __init__(self):
        self.records = {"CSAT Responses": []}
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


class FakeResend:

    def __init__(self, error=None):
        self.error = error
        self.sent_emails = []

    def send_email(self, *, recipient, subject, html):
        if self.error:
            raise self.error

        self.sent_emails.append(
            {
                "recipient": recipient,
                "subject": subject,
                "html": html,
            }
        )

        return {"id": "email-123"}


@pytest.fixture
def setup_csat(monkeypatch):
    monkeypatch.setattr(settings, "demo_mode", False)
    monkeypatch.setattr(settings, "secret_key", "test-secret")
    monkeypatch.setattr(settings, "csat_token_expiry_hours", 72)
    monkeypatch.setattr(settings, "email_mode", "development")
    monkeypatch.setattr(
        settings,
        "resend_test_email",
        "test@example.com",
    )
    monkeypatch.setattr(
        settings,
        "app_base_url",
        "http://127.0.0.1:8000",
    )

    # Keep the rest of your existing fixture unchanged.

    airtable = FakeAirtable()
    resend = FakeResend()
    tokens = CSATTokenService()

    service = CSATService(
        airtable=airtable,
        resend=resend,
        token_service=tokens,
    )

    conversation = {
        "conversation_id": "conversation-123",
        "customer_email": "test@example.com",
        "customer_name": "Test Customer",
        "status": "resolved",
    }

    return service, airtable, resend, tokens, conversation


def test_issue_survey_successfully(setup_csat):
    service, airtable, resend, _, conversation = setup_csat

    result = service.issue_survey(conversation)

    assert result["status"] == "sent"
    assert len(resend.sent_emails) == 1

    survey = airtable.records["CSAT Responses"][0]["fields"]

    assert survey["survey_status"] == "sent"
    assert survey["survey_id"]
    assert survey["conversation_id"] == "conversation-123"
    assert survey["sent_at"]


def test_issue_survey_requires_resolved_conversation(setup_csat):
    service, _, _, _, conversation = setup_csat

    conversation["status"] = "open"

    with pytest.raises(CSATError, match="resolved"):
        service.issue_survey(conversation)


def test_issue_survey_requires_customer_email(setup_csat):
    service, _, _, _, conversation = setup_csat

    conversation["customer_email"] = ""

    with pytest.raises(CSATError, match="email"):
        service.issue_survey(conversation)


def test_development_mode_blocks_unapproved_recipient(setup_csat):
    service, airtable, resend, _, conversation = setup_csat

    conversation["customer_email"] = "customer@example.com"

    result = service.issue_survey(conversation)

    assert result["status"] == "pending"
    assert len(resend.sent_emails) == 0

    survey = airtable.records["CSAT Responses"][0]["fields"]

    assert survey["survey_status"] == "pending"


def test_duplicate_survey_is_not_sent_again(setup_csat):
    service, airtable, resend, _, conversation = setup_csat

    first = service.issue_survey(conversation)
    second = service.issue_survey(conversation)

    assert first["status"] == "sent"
    assert second["status"] == "sent"

    assert first["survey_id"] == second["survey_id"]
    assert len(resend.sent_emails) == 1
    assert len(airtable.records["CSAT Responses"]) == 1


@pytest.mark.parametrize(
    "status",
    ["sending", "delivery_unknown"],
)
def test_uncertain_survey_is_never_automatically_resent(
    setup_csat,
    status,
):
    service, airtable, resend, _, conversation = setup_csat

    survey = airtable.create_record(
        "CSAT Responses",
        {
            "survey_id": "survey-123",
            "conversation_id": conversation["conversation_id"],
            "customer_email": conversation["customer_email"],
            "survey_status": status,
        },
    )

    result = service.issue_survey(conversation)

    assert result["status"] == status
    assert len(resend.sent_emails) == 0
    assert survey["fields"]["survey_status"] == status


def test_confirmed_resend_rejection_marks_survey_failed(setup_csat):
    service, airtable, resend, _, conversation = setup_csat

    resend.error = ResendError(
        "Resend rejected the request.",
        delivery_uncertain=False,
    )

    with pytest.raises(CSATError, match="rejected"):
        service.issue_survey(conversation)

    survey = airtable.records["CSAT Responses"][0]["fields"]

    assert survey["survey_status"] == "failed"


def test_uncertain_resend_delivery_is_not_retried(setup_csat):
    service, airtable, resend, _, conversation = setup_csat

    resend.error = ResendError(
        "Timeout",
        delivery_uncertain=True,
    )

    with pytest.raises(CSATError, match="uncertain"):
        service.issue_survey(conversation)

    survey = airtable.records["CSAT Responses"][0]["fields"]

    assert survey["survey_status"] == "delivery_unknown"

    resend.error = None

    result = service.issue_survey(conversation)

    assert result["status"] == "delivery_unknown"
    assert len(resend.sent_emails) == 0


def test_confirmed_failed_survey_can_be_retried(setup_csat):
    service, airtable, resend, _, conversation = setup_csat

    resend.error = ResendError(
        "Rejected",
        delivery_uncertain=False,
    )

    with pytest.raises(CSATError):
        service.issue_survey(conversation)

    resend.error = None

    result = service.issue_survey(conversation)

    assert result["status"] == "sent"
    assert len(airtable.records["CSAT Responses"]) == 1
    assert len(resend.sent_emails) == 1


def test_successful_submission(setup_csat):
    service, airtable, _, tokens, conversation = setup_csat

    service.issue_survey(conversation)

    survey = airtable.records["CSAT Responses"][0]["fields"]

    token = tokens.generate(
        conversation_id=conversation["conversation_id"],
        survey_id=survey["survey_id"],
    )

    result = service.submit_response(
        token=token,
        rating=5,
        feedback="Excellent support.",
    )

    assert result["status"] == "submitted"

    assert survey["survey_status"] == "submitted"
    assert survey["rating"] == 5
    assert survey["feedback"] == "Excellent support."
    assert survey["submitted_at"]


@pytest.mark.parametrize("rating", [0, 6, -1, 10, True, 3.5])
def test_invalid_rating_is_rejected(setup_csat, rating):
    service, _, _, tokens, conversation = setup_csat

    token = tokens.generate(
        conversation_id=conversation["conversation_id"],
        survey_id="survey-123",
    )

    with pytest.raises(CSATError, match="Rating"):
        service.submit_response(
            token=token,
            rating=rating,
        )


def test_duplicate_submission_is_rejected(setup_csat):
    service, _, _, tokens, conversation = setup_csat

    service.issue_survey(conversation)

    survey = service._find_survey(conversation["conversation_id"])

    token = tokens.generate(
        conversation_id=conversation["conversation_id"],
        survey_id=survey["survey_id"],
    )

    service.submit_response(
        token=token,
        rating=4,
    )

    with pytest.raises(CSATError, match="already been submitted"):
        service.submit_response(
            token=token,
            rating=5,
        )


def test_invalid_token_is_rejected(setup_csat):
    service, _, _, _, _ = setup_csat

    with pytest.raises(CSATError):
        service.submit_response(
            token="invalid-token",
            rating=4,
        )


def test_feedback_length_is_validated(setup_csat):
    service, _, _, tokens, conversation = setup_csat

    token = tokens.generate(
        conversation_id=conversation["conversation_id"],
        survey_id="survey-123",
    )

    with pytest.raises(CSATError, match="3000"):
        service.submit_response(
            token=token,
            rating=4,
            feedback="x" * 3001,
        )


def test_summary_calculates_average(setup_csat):
    service, airtable, _, _, _ = setup_csat

    ratings = [5, 4, 3, 5, 4]

    for index, rating in enumerate(ratings):
        airtable.create_record(
            "CSAT Responses",
            {
                "survey_id": f"survey-{index}",
                "survey_status": "submitted",
                "rating": rating,
            },
        )

    airtable.create_record(
        "CSAT Responses",
        {
            "survey_id": "pending-survey",
            "survey_status": "pending",
            "rating": 1,
        },
    )

    result = service.get_summary()

    assert result["total_responses"] == 5
    assert result["average_rating"] == 4.2


def test_summary_returns_none_when_no_responses(setup_csat):
    service, _, _, _, _ = setup_csat

    result = service.get_summary()

    assert result["total_responses"] == 0
    assert result["average_rating"] is None


def test_summary_ignores_invalid_ratings(setup_csat):
    service, airtable, _, _, _ = setup_csat

    for index, rating in enumerate([5, 0, 6, True, 3]):
        airtable.create_record(
            "CSAT Responses",
            {
                "survey_id": f"survey-{index}",
                "survey_status": "submitted",
                "rating": rating,
            },
        )

    result = service.get_summary()

    assert result["total_responses"] == 2
    assert result["average_rating"] == 4.0


def test_demo_mode_allows_simulated_csat_email_to_customer(monkeypatch):
    monkeypatch.setattr(settings, "demo_mode", True)
    monkeypatch.setattr(settings, "email_mode", "development")
    monkeypatch.setattr(
        settings,
        "resend_test_email",
        "admin@example.com",
    )
    monkeypatch.setattr(settings, "secret_key", "test-secret")
    monkeypatch.setattr(settings, "csat_token_expiry_hours", 72)
    monkeypatch.setattr(
        settings,
        "app_base_url",
        "http://127.0.0.1:8000",
    )

    airtable = FakeAirtable()
    resend = FakeResend()

    service = CSATService(
        airtable=airtable,
        resend=resend,
        token_service=CSATTokenService(),
    )

    conversation = {
        "conversation_id": "demo-conversation-123",
        "customer_email": "customer@example.com",
        "customer_name": "Demo Customer",
        "status": "resolved",
    }

    result = service.issue_survey(conversation)

    assert result["status"] == "sent"
    assert len(resend.sent_emails) == 1
    assert resend.sent_emails[0]["recipient"] == "customer@example.com"

    survey = airtable.records["CSAT Responses"][0]["fields"]

    assert survey["survey_status"] == "sent"
    assert survey["customer_email"] == "customer@example.com"

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.classification import IntentCategory


class SupportChatRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    message: str = Field(min_length=1, max_length=10000)
    customer_email: str | None = Field(default=None, max_length=320)
    customer_name: str | None = Field(default=None, max_length=150)
    request_id: str | None = Field(default=None, max_length=150)
    conversation_id: str | None = Field(default=None, max_length=100)

    @field_validator("message")
    @classmethod
    def validate_message(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Message cannot be blank.")
        return value.strip()

    @model_validator(mode="after")
    def validate_conversation_owner(self):
        if self.conversation_id and not self.customer_email:
            raise ValueError(
                "Customer email is required to continue an existing conversation."
            )
        return self


class SourceCitation(BaseModel):
    citation_id: str
    source_filename: str
    section_title: str
    question_id: str | None = None
    relevance_score: float


class SupportChatResponse(BaseModel):
    status: Literal["answered", "escalated"]
    message: str
    intent: IntentCategory
    confidence: float = Field(ge=0, le=1)
    frustration_detected: bool = False
    escalation_reasons: list[str] = Field(default_factory=list)
    sources: list[SourceCitation] = Field(default_factory=list)
    identified_intents: list[IntentCategory] = Field(default_factory=list)
    conversation_id: str | None = None

    zendesk_ticket_id: int | None = None
    zendesk_ticket_status: Literal[
        "not_required",
        "created",
        "already_exists",
        "pending",
        "failed",
        "not_configured",
    ] = "not_required"

    llm_provider: Literal["gemini", "groq"] | None = None

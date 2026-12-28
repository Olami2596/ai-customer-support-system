from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class IntentCategory(str, Enum):
    GENERAL_QUESTION = "general_question"
    COMPLAINT = "complaint"
    REFUND_REQUEST = "refund_request"
    TECHNICAL_ISSUE = "technical_issue"


class ClassificationRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    message: str = Field(
        ...,
        min_length=1,
        max_length=10000,
        description="The customer's message to classify.",
    )

    @field_validator("message")
    @classmethod
    def message_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Customer message cannot be blank.")
        return value.strip()


class ClassificationOutput(BaseModel):
    """The structured fields expected from an LLM provider."""

    model_config = ConfigDict(extra="forbid")

    intent: IntentCategory
    reason: str = Field(min_length=3, max_length=500)


class ClassificationResponse(ClassificationOutput):
    """The API response, including application-controlled provider metadata."""

    provider: Literal["gemini", "groq"]
    model: str

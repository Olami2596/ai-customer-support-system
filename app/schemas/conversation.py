from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ConversationStatus = Literal[
    "open",
    "pending",
    "resolved",
    "closed",
]

MessageSender = Literal[
    "customer",
    "assistant",
    "agent",
    "system",
]


class ConversationCreate(BaseModel):
    customer_email: str | None = None
    customer_name: str | None = None


class ConversationResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    conversation_id: str
    customer_id: str | None = None
    customer_email: str | None = None
    customer_name: str | None = None
    status: ConversationStatus = "open"
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None = None


class MessageCreate(BaseModel):
    conversation_id: str
    sender: MessageSender
    content: str = Field(min_length=1, max_length=10000)
    intent: str | None = None


class MessageResponse(BaseModel):
    message_id: str
    conversation_id: str
    sender: MessageSender
    content: str
    intent: str | None = None
    timestamp: datetime

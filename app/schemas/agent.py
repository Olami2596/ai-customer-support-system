from typing import Literal

from pydantic import BaseModel


class AgentConversationStatusUpdateRequest(BaseModel):
    status: Literal["open", "pending", "resolved", "closed"]


class AgentConversationStatusUpdateResponse(BaseModel):
    conversation_id: str
    status: str
    updated_at: str
    resolved_at: str | None = None
    csat_survey: dict | None = None


class AgentCSATRetryResponse(BaseModel):
    status: str
    survey_id: str | None = None
    message: str | None = None

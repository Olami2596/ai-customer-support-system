from datetime import date

from pydantic import BaseModel, Field


class DailyAnalytics(BaseModel):
    date: date
    conversations: int = Field(ge=0)
    resolved_conversations: int = Field(ge=0)
    escalated_conversations: int = Field(ge=0)
    tickets_created: int = Field(ge=0)
    csat_responses: int = Field(ge=0)
    average_csat: float | None = None


class AnalyticsSummaryResponse(BaseModel):
    start_date: date | None = None
    end_date: date | None = None

    conversation_volume: int = Field(ge=0)
    ticket_volume: int = Field(ge=0)

    resolved_conversations: int = Field(ge=0)
    resolution_rate: float = Field(ge=0, le=100)

    escalated_conversations: int = Field(ge=0)
    escalation_rate: float = Field(ge=0, le=100)

    csat_responses: int = Field(ge=0)
    average_csat: float | None = None

    daily_trends: list[DailyAnalytics] = Field(default_factory=list)

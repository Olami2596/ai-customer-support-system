from pydantic import BaseModel, Field


class CSATSubmissionRequest(BaseModel):
    token: str = Field(min_length=1)
    rating: int = Field(ge=1, le=5)
    feedback: str | None = Field(default=None, max_length=3000)


class CSATSubmissionResponse(BaseModel):
    status: str
    message: str


class CSATSummaryResponse(BaseModel):
    total_responses: int
    average_rating: float | None

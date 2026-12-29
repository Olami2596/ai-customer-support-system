from datetime import date

from pydantic import BaseModel

from app.schemas.analytics import AnalyticsSummaryResponse


class ReportBreakdown(BaseModel):
    name: str
    count: int
    percentage: float


class MetricComparison(BaseModel):
    current: float | None
    previous: float | None
    difference: float | None
    percentage_change: float | None


class WeeklyReportResponse(BaseModel):
    period_start: date
    period_end: date

    previous_period_start: date
    previous_period_end: date

    current_metrics: AnalyticsSummaryResponse
    previous_metrics: AnalyticsSummaryResponse

    metric_comparisons: dict[str, MetricComparison]

    top_customer_intents: list[ReportBreakdown]
    top_escalated_intents: list[ReportBreakdown]
    top_escalation_reasons: list[ReportBreakdown]

    insights: list[str]
    data_notes: list[str]

    markdown_report: str

import logging
from collections import Counter
from datetime import date, datetime, timedelta, timezone

from app.integrations.airtable_client import (
    AirtableClient,
    AirtableError,
)
from app.services.analytics_service import (
    AnalyticsError,
    AnalyticsService,
)
from app.schemas.reports import (
    MetricComparison,
    ReportBreakdown,
    WeeklyReportResponse,
)

logger = logging.getLogger(__name__)


class WeeklyReportError(Exception):
    """Raised when a weekly performance report cannot be generated."""


class WeeklyReportService:

    CONVERSATIONS_TABLE = "Conversations"
    MESSAGES_TABLE = "Messages"

    MAX_RECORDS = 100000

    def __init__(
        self,
        airtable=None,
        analytics_service=None,
    ):
        self.airtable = airtable or AirtableClient()

        self.analytics = analytics_service or AnalyticsService(airtable=self.airtable)

    @staticmethod
    def _parse_date(value) -> date | None:

        if not value:
            return None

        if isinstance(value, datetime):
            return value.date()

        if isinstance(value, date):
            return value

        try:
            return datetime.fromisoformat(str(value).replace("Z", "+00:00")).date()

        except (ValueError, TypeError):
            return None

    @staticmethod
    def _is_true(value) -> bool:

        if isinstance(value, bool):
            return value

        return str(value).strip().casefold() in (
            "true",
            "yes",
            "1",
        )

    @staticmethod
    def _previous_completed_week() -> date:

        today = datetime.now(timezone.utc).date()

        current_week_start = today - timedelta(days=today.weekday())

        return current_week_start - timedelta(days=7)

    def _fetch_records(self, table: str) -> list[dict]:

        try:
            records = self.airtable.list_records(
                table,
                max_records=self.MAX_RECORDS,
            )

            if len(records) >= self.MAX_RECORDS:
                raise WeeklyReportError(
                    f"{table} exceeds the reporting retrieval limit. "
                    "Complete pagination or use aggregated queries "
                    "before generating reports."
                )

            return records

        except AirtableError as exc:
            logger.exception(
                "Unable to retrieve weekly reporting data from %s.",
                table,
            )

            raise WeeklyReportError(
                f"Unable to retrieve {table} reporting data."
            ) from exc

    @staticmethod
    def _in_period(
        record_date: date | None,
        start_date: date,
        end_date: date,
    ) -> bool:

        return record_date is not None and start_date <= record_date <= end_date

    @staticmethod
    def _build_breakdown(
        counter: Counter,
        denominator: int,
        limit: int = 5,
    ) -> list[ReportBreakdown]:

        results = []

        for name, count in counter.most_common(limit):

            percentage = round((count / denominator) * 100, 2) if denominator else 0.0

            results.append(
                ReportBreakdown(
                    name=name,
                    count=count,
                    percentage=percentage,
                )
            )

        return results

    @staticmethod
    def _compare_metrics(
        current,
        previous,
    ) -> MetricComparison:

        if current is None or previous is None:

            return MetricComparison(
                current=current,
                previous=previous,
                difference=None,
                percentage_change=None,
            )

        difference = round(current - previous, 2)

        if previous == 0:

            percentage_change = 0.0 if current == 0 else None

        else:

            percentage_change = round(
                (difference / abs(previous)) * 100,
                2,
            )

        return MetricComparison(
            current=current,
            previous=previous,
            difference=difference,
            percentage_change=percentage_change,
        )

    def _build_insights(
        self,
        current_metrics,
        comparisons: dict,
        top_intents: list,
        top_escalated_intents: list,
        top_reasons: list,
    ) -> list[str]:

        insights = []

        resolution_change = comparisons["resolution_rate"].difference

        escalation_change = comparisons["escalation_rate"].difference

        csat_change = comparisons["average_csat"].difference

        if current_metrics.conversation_volume == 0:

            insights.append(
                "No conversations were recorded during this reporting "
                "period. There is insufficient activity to evaluate "
                "support performance."
            )

        else:

            if resolution_change is not None and resolution_change <= -5:
                insights.append(
                    "The resolution rate decreased by at least "
                    "5 percentage points. Review unresolved cases, "
                    "support-team capacity and resolution bottlenecks."
                )

            if escalation_change is not None and escalation_change >= 5:
                insights.append(
                    "The escalation rate increased by at least "
                    "5 percentage points. Investigate knowledge gaps, "
                    "low-confidence responses and customer frustration."
                )

            if csat_change is not None and csat_change <= -0.3:
                insights.append(
                    "Average customer satisfaction declined by at least "
                    "0.3 points. Review recent customer feedback and "
                    "identify causes of dissatisfaction."
                )

        if current_metrics.csat_responses == 0:

            insights.append(
                "No valid CSAT responses were recorded this week. "
                "Collect more customer feedback before drawing "
                "conclusions about satisfaction."
            )

        if top_intents:

            leading = top_intents[0]

            if leading.percentage >= 25:

                insights.append(
                    f"'{leading.name}' is the most common customer issue, "
                    f"representing {leading.percentage}% of recorded "
                    "support interactions. Review the relevant FAQ and "
                    "knowledge-base content for improvement opportunities."
                )

        if top_escalated_intents:

            leading = top_escalated_intents[0]

            insights.append(
                f"'{leading.name}' generated the most escalated "
                "conversations. Review the support guidance and "
                "escalation rules for this intent."
            )

        if top_reasons:

            leading = top_reasons[0]

            insights.append(
                f"The most frequent escalation reason was "
                f"'{leading.name}', appearing in {leading.count} "
                "conversations. Investigate whether this pattern "
                "can be reduced through better knowledge coverage "
                "or workflow improvements."
            )

        if not insights:

            insights.append(
                "No major performance warning was identified by the "
                "current reporting rules. Continue monitoring support "
                "volume, resolution performance and customer satisfaction."
            )

        return insights

    @staticmethod
    def _build_markdown(
        period_start,
        period_end,
        previous_start,
        previous_end,
        current,
        previous,
        comparisons,
        top_intents,
        top_escalated_intents,
        top_reasons,
        insights,
        data_notes,
    ) -> str:

        lines = [
            "# Weekly Customer Support Performance Report",
            "",
            f"**Reporting period:** {period_start} to {period_end}",
            f"**Comparison period:** {previous_start} to {previous_end}",
            "",
            "## 1. Support Performance",
            "",
            "| Metric | Current Week | Previous Week | Difference |",
            "|---|---:|---:|---:|",
        ]

        metric_labels = {
            "conversation_volume": "Conversations",
            "ticket_volume": "Zendesk Tickets",
            "resolution_rate": "Resolution Rate (%)",
            "escalation_rate": "Escalation Rate (%)",
            "average_csat": "Average CSAT",
        }

        for key, label in metric_labels.items():

            comparison = comparisons[key]

            current_value = (
                "N/A" if comparison.current is None else str(comparison.current)
            )

            previous_value = (
                "N/A" if comparison.previous is None else str(comparison.previous)
            )

            difference = (
                "N/A" if comparison.difference is None else str(comparison.difference)
            )

            lines.append(
                f"| {label} | {current_value} | " f"{previous_value} | {difference} |"
            )

        def add_breakdown(title, items):

            lines.extend(
                [
                    "",
                    f"## {title}",
                    "",
                ]
            )

            if not items:
                lines.append("No records available for this period.")
                return

            lines.extend(
                [
                    "| Category | Count | Percentage |",
                    "|---|---:|---:|",
                ]
            )

            for item in items:

                lines.append(f"| {item.name} | {item.count} | " f"{item.percentage}% |")

        add_breakdown(
            "2. Common Customer Issues",
            top_intents,
        )

        add_breakdown(
            "3. Most Escalated Customer Intents",
            top_escalated_intents,
        )

        add_breakdown(
            "4. Escalation Reasons",
            top_reasons,
        )

        lines.extend(
            [
                "",
                "## 5. Operational Insights",
                "",
            ]
        )

        for index, insight in enumerate(insights, start=1):

            lines.append(f"{index}. {insight}")

        lines.extend(
            [
                "",
                "## 6. Data Notes",
                "",
            ]
        )

        for note in data_notes:

            lines.append(f"- {note}")

        lines.extend(
            [
                "",
                "---",
                "",
                "*Generated by the NexaFlow AI Customer Support Automation System.*",
            ]
        )

        return "\n".join(lines)

    def generate_report(
        self,
        *,
        week_start: date | None = None,
    ) -> WeeklyReportResponse:

        period_start = (
            week_start if week_start is not None else self._previous_completed_week()
        )

        if period_start.weekday() != 0:

            raise ValueError("week_start must be a Monday.")

        period_end = period_start + timedelta(days=6)

        previous_start = period_start - timedelta(days=7)

        previous_end = period_start - timedelta(days=1)

        try:

            current_metrics = self.analytics.get_summary(
                start_date=period_start,
                end_date=period_end,
            )

            previous_metrics = self.analytics.get_summary(
                start_date=previous_start,
                end_date=previous_end,
            )

            conversations = self._fetch_records(self.CONVERSATIONS_TABLE)

            messages = self._fetch_records(self.MESSAGES_TABLE)

        except AnalyticsError as exc:

            logger.exception("Unable to calculate weekly analytics.")

            raise WeeklyReportError(
                "Unable to calculate weekly performance metrics."
            ) from exc

        # -------------------------------------------------
        # 1. Identify conversations in the reporting week.
        # -------------------------------------------------

        selected_conversations = []

        for record in conversations:

            fields = record.get("fields") or {}

            created_date = self._parse_date(fields.get("created_at"))

            if self._in_period(
                created_date,
                period_start,
                period_end,
            ):

                selected_conversations.append(fields)

        # -------------------------------------------------
        # 2. Identify common customer issues from messages.
        # -------------------------------------------------

        intent_counts = Counter()

        for record in messages:

            fields = record.get("fields") or {}

            if str(fields.get("sender", "")).casefold() != "assistant":
                continue

            message_date = self._parse_date(fields.get("timestamp"))

            if not self._in_period(
                message_date,
                period_start,
                period_end,
            ):
                continue

            intent = str(fields.get("intent") or "").strip()

            if intent:
                intent_counts[intent] += 1

        top_intents = self._build_breakdown(
            intent_counts,
            sum(intent_counts.values()),
        )

        # -------------------------------------------------
        # 3. Identify escalated conversations.
        # -------------------------------------------------

        escalated_intent_counts = Counter()

        escalation_reason_counts = Counter()

        for fields in selected_conversations:

            if not self._is_true(fields.get("escalated", False)):
                continue

            intent = str(fields.get("intent") or "").strip()

            if intent:
                escalated_intent_counts[intent] += 1

            raw_reasons = fields.get("escalation_reasons") or ""

            if isinstance(raw_reasons, str):

                reasons = {
                    reason.strip()
                    for reason in raw_reasons.splitlines()
                    if reason.strip()
                }

                escalation_reason_counts.update(reasons)

        top_escalated_intents = self._build_breakdown(
            escalated_intent_counts,
            sum(escalated_intent_counts.values()),
        )

        top_reasons = self._build_breakdown(
            escalation_reason_counts,
            sum(escalation_reason_counts.values()),
        )

        # -------------------------------------------------
        # 4. Compare weekly metrics.
        # -------------------------------------------------

        metric_names = (
            "conversation_volume",
            "ticket_volume",
            "resolution_rate",
            "escalation_rate",
            "average_csat",
        )

        comparisons = {}

        for metric in metric_names:

            comparisons[metric] = self._compare_metrics(
                getattr(current_metrics, metric),
                getattr(previous_metrics, metric),
            )

        # -------------------------------------------------
        # 5. Generate operational insights.
        # -------------------------------------------------

        insights = self._build_insights(
            current_metrics,
            comparisons,
            top_intents,
            top_escalated_intents,
            top_reasons,
        )

        data_notes = [
            "Common customer issues are grouped using the primary intent "
            "saved on assistant messages. This counts support interactions, "
            "not unique customers.",
            "Escalation patterns use the escalation metadata stored on "
            "conversation records. They represent conversation-level "
            "metadata, not a complete history of every escalation event.",
            "Resolution rate uses the current status of conversations "
            "created during each reporting period. It does not strictly "
            "count resolutions completed during that week.",
        ]

        # -------------------------------------------------
        # 6. Generate the human-readable report.
        # -------------------------------------------------

        markdown_report = self._build_markdown(
            period_start,
            period_end,
            previous_start,
            previous_end,
            current_metrics,
            previous_metrics,
            comparisons,
            top_intents,
            top_escalated_intents,
            top_reasons,
            insights,
            data_notes,
        )

        return WeeklyReportResponse(
            period_start=period_start,
            period_end=period_end,
            previous_period_start=previous_start,
            previous_period_end=previous_end,
            current_metrics=current_metrics,
            previous_metrics=previous_metrics,
            metric_comparisons=comparisons,
            top_customer_intents=top_intents,
            top_escalated_intents=top_escalated_intents,
            top_escalation_reasons=top_reasons,
            insights=insights,
            data_notes=data_notes,
            markdown_report=markdown_report,
        )

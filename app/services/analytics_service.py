import logging
import math

from collections import defaultdict
from datetime import date, datetime

from app.integrations.airtable_client import (
    AirtableClient,
    AirtableError,
)
from app.schemas.analytics import (
    AnalyticsSummaryResponse,
    DailyAnalytics,
)

logger = logging.getLogger(__name__)


class AnalyticsError(Exception):
    """Raised when support analytics cannot be calculated."""


class AnalyticsService:

    CONVERSATIONS_TABLE = "Conversations"
    CSAT_TABLE = "CSAT Responses"

    MAX_RECORDS = 100000

    def __init__(self, airtable=None):
        self.airtable = airtable or AirtableClient()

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
    def _valid_rating(value) -> float | None:
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or not 1 <= value <= 5
        ):
            return None

        return float(value)

    def _fetch_records(self, table: str) -> list[dict]:
        try:
            records = self.airtable.list_records(
                table,
                max_records=self.MAX_RECORDS,
            )

            if len(records) >= self.MAX_RECORDS:
                raise AnalyticsError(
                    f"{table} exceeds the analytics retrieval limit. "
                    "Complete pagination or use aggregated queries "
                    "before reporting."
                )

            return records

        except AirtableError as exc:
            logger.exception(
                "Unable to retrieve analytics records from %s.",
                table,
            )
            raise AnalyticsError(f"Unable to retrieve {table} analytics data.") from exc

    @staticmethod
    def _within_range(
        record_date: date | None,
        start_date: date | None,
        end_date: date | None,
    ) -> bool:

        if start_date is None and end_date is None:
            return True

        if record_date is None:
            return False

        if start_date and record_date < start_date:
            return False

        if end_date and record_date > end_date:
            return False

        return True

    @staticmethod
    def _percentage(numerator: int, denominator: int) -> float:
        if denominator == 0:
            return 0.0

        return round((numerator / denominator) * 100, 2)

    def get_summary(
        self,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> AnalyticsSummaryResponse:

        if start_date and end_date and start_date > end_date:
            raise ValueError("Start date cannot be after end date.")

        conversations = self._fetch_records(self.CONVERSATIONS_TABLE)

        csat_records = self._fetch_records(self.CSAT_TABLE)

        selected_conversations = []

        for record in conversations:
            fields = record.get("fields", {})

            created_date = self._parse_date(fields.get("created_at"))

            if not self._within_range(
                created_date,
                start_date,
                end_date,
            ):
                continue

            selected_conversations.append((fields, created_date))

        selected_csat = []

        for record in csat_records:
            fields = record.get("fields", {})

            if fields.get("survey_status") != "submitted":
                continue

            rating = self._valid_rating(fields.get("rating"))

            if rating is None:
                continue

            submitted_date = self._parse_date(fields.get("submitted_at"))

            if not self._within_range(
                submitted_date,
                start_date,
                end_date,
            ):
                continue

            selected_csat.append((rating, submitted_date))

        conversation_volume = len(selected_conversations)

        resolved_count = 0
        escalated_count = 0
        ticket_ids = set()

        daily = defaultdict(
            lambda: {
                "conversations": 0,
                "resolved": 0,
                "escalated": 0,
                "tickets": set(),
            }
        )

        for fields, created_date in selected_conversations:

            status = str(fields.get("status", "")).casefold()

            is_resolved = status in ("resolved", "closed")

            is_escalated = self._is_true(fields.get("escalated", False))

            ticket_id = fields.get("zendesk_ticket_id")

            if is_resolved:
                resolved_count += 1

            if is_escalated:
                escalated_count += 1

            if ticket_id not in (None, ""):
                ticket_ids.add(str(ticket_id))

            if created_date:
                day = daily[created_date]

                day["conversations"] += 1

                if is_resolved:
                    day["resolved"] += 1

                if is_escalated:
                    day["escalated"] += 1

                if ticket_id not in (None, ""):
                    day["tickets"].add(str(ticket_id))

        ratings_by_day = defaultdict(list)

        for rating, submitted_date in selected_csat:
            if submitted_date:
                ratings_by_day[submitted_date].append(rating)

        csat_ratings = [rating for rating, _ in selected_csat]

        average_csat = (
            round(sum(csat_ratings) / len(csat_ratings), 2) if csat_ratings else None
        )

        trend_dates = sorted(set(daily.keys()) | set(ratings_by_day.keys()))

        daily_trends = []

        for day in trend_dates:
            values = daily[day]
            day_ratings = ratings_by_day[day]

            daily_trends.append(
                DailyAnalytics(
                    date=day,
                    conversations=values["conversations"],
                    resolved_conversations=values["resolved"],
                    escalated_conversations=values["escalated"],
                    tickets_created=len(values["tickets"]),
                    csat_responses=len(day_ratings),
                    average_csat=(
                        round(
                            sum(day_ratings) / len(day_ratings),
                            2,
                        )
                        if day_ratings
                        else None
                    ),
                )
            )

        return AnalyticsSummaryResponse(
            start_date=start_date,
            end_date=end_date,
            conversation_volume=conversation_volume,
            ticket_volume=len(ticket_ids),
            resolved_conversations=resolved_count,
            resolution_rate=self._percentage(
                resolved_count,
                conversation_volume,
            ),
            escalated_conversations=escalated_count,
            escalation_rate=self._percentage(
                escalated_count,
                conversation_volume,
            ),
            csat_responses=len(csat_ratings),
            average_csat=average_csat,
            daily_trends=daily_trends,
        )

import logging
import threading

from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.core.config import settings
from app.services.report_email_service import (
    ReportEmailError,
    ReportEmailService,
)

logger = logging.getLogger(__name__)


class ReportScheduler:

    JOB_ID = "nexaflow_weekly_performance_report"

    def __init__(
        self,
        email_service=None,
        scheduler=None,
    ):
        self.email_service = email_service or ReportEmailService()
        self.scheduler = scheduler
        self._lock = threading.RLock()

    def start(self) -> bool:

        with self._lock:

            if settings.demo_mode:
                logger.info("Weekly report scheduler is disabled in demo mode.")
                return False

            if not settings.report_scheduler_enabled:
                logger.info("Weekly report scheduler is disabled.")
                return False

            if not settings.report_recipient_email:
                logger.warning(
                    "Weekly report scheduler was not started: "
                    "REPORT_RECIPIENT_EMAIL is missing."
                )
                return False

            if not settings.resend_api_key or not settings.sender_email:
                logger.warning(
                    "Weekly report scheduler was not started: "
                    "Resend configuration is incomplete."
                )
                return False

            if settings.demo_mode:
                logger.info("Weekly report scheduler is disabled in demo mode.")
                return False

            try:
                timezone = ZoneInfo(settings.report_schedule_timezone)

                if self.scheduler is None:
                    self.scheduler = AsyncIOScheduler(
                        timezone=timezone,
                    )

                existing_job = self.scheduler.get_job(self.JOB_ID)

                if existing_job is None:
                    trigger = CronTrigger(
                        day_of_week=settings.report_schedule_day_of_week,
                        hour=settings.report_schedule_hour,
                        minute=settings.report_schedule_minute,
                        timezone=timezone,
                    )

                    self.scheduler.add_job(
                        self.run_weekly_report,
                        trigger=trigger,
                        id=self.JOB_ID,
                        name="NexaFlow Weekly Performance Report",
                        replace_existing=True,
                        coalesce=True,
                        max_instances=1,
                        misfire_grace_time=3600,
                    )

                if not self.scheduler.running:
                    self.scheduler.start()

                logger.info(
                    "Weekly report scheduler started. "
                    "Schedule: %s at %02d:%02d (%s).",
                    settings.report_schedule_day_of_week,
                    settings.report_schedule_hour,
                    settings.report_schedule_minute,
                    settings.report_schedule_timezone,
                )

                return True

            except Exception:
                logger.exception("Unable to start the weekly report scheduler.")
                return False

    def run_weekly_report(self) -> dict:

        logger.info("Starting scheduled weekly support report.")

        try:
            result = self.email_service.generate_and_send()

            if result.get("status") == "skipped":
                logger.warning(
                    "Weekly report generation or delivery was skipped: %s",
                    result.get("reason"),
                )
            else:
                logger.info("Scheduled weekly report completed successfully.")

            return result

        except ReportEmailError as exc:

            if exc.delivery_uncertain:
                logger.error(
                    "Weekly report delivery outcome is uncertain. "
                    "Manual verification is required."
                )
            else:
                logger.exception("Weekly report generation or delivery failed.")

            return {
                "status": ("delivery_unknown" if exc.delivery_uncertain else "failed"),
            }

        except Exception:
            logger.exception("Unexpected scheduled weekly reporting failure.")

            return {
                "status": "failed",
            }

    def shutdown(self) -> None:

        with self._lock:

            if self.scheduler is None:
                return

            if not self.scheduler.running:
                return

            try:
                self.scheduler.shutdown(wait=False)

                logger.info("Weekly report scheduler shut down.")

            except Exception:
                logger.exception(
                    "Error while shutting down the weekly report scheduler."
                )

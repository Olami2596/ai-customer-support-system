from app.core.config import settings
from app.services.report_email_service import ReportEmailError
from app.services.report_scheduler import ReportScheduler


class FakeScheduler:

    def __init__(self):
        self.running = False
        self.jobs = {}
        self.add_job_calls = 0
        self.shutdown_calls = 0

    def get_job(self, job_id):
        return self.jobs.get(job_id)

    def add_job(self, function, trigger, **kwargs):

        self.add_job_calls += 1

        self.jobs[kwargs["id"]] = {
            "function": function,
            "trigger": trigger,
            **kwargs,
        }

    def start(self):
        self.running = True

    def shutdown(self, wait=False):
        self.running = False
        self.shutdown_calls += 1


class FakeEmailService:

    def __init__(self, result=None, error=None):
        self.result = result or {"status": "sent"}
        self.error = error
        self.called = False

    def generate_and_send(self):
        self.called = True

        if self.error:
            raise self.error

        return self.result


def configure_scheduler(monkeypatch):

    monkeypatch.setattr(
        settings,
        "report_scheduler_enabled",
        True,
    )

    monkeypatch.setattr(
        settings,
        "report_recipient_email",
        "admin@example.com",
    )

    monkeypatch.setattr(
        settings,
        "resend_api_key",
        "test_api_key",
    )

    monkeypatch.setattr(
        settings,
        "sender_email",
        "reports@example.com",
    )

    monkeypatch.setattr(
        settings,
        "report_schedule_day_of_week",
        "mon",
    )

    monkeypatch.setattr(
        settings,
        "report_schedule_hour",
        8,
    )

    monkeypatch.setattr(
        settings,
        "report_schedule_minute",
        0,
    )

    monkeypatch.setattr(
        settings,
        "report_schedule_timezone",
        "Africa/Lagos",
    )

    monkeypatch.setattr(settings, "demo_mode", False)


def test_scheduler_starts(monkeypatch):

    configure_scheduler(monkeypatch)

    fake_scheduler = FakeScheduler()

    service = ReportScheduler(
        email_service=FakeEmailService(),
        scheduler=fake_scheduler,
    )

    result = service.start()

    assert result is True
    assert fake_scheduler.running is True

    assert ReportScheduler.JOB_ID in fake_scheduler.jobs

    job = fake_scheduler.jobs[ReportScheduler.JOB_ID]

    assert job["max_instances"] == 1
    assert job["coalesce"] is True


def test_scheduler_does_not_register_duplicate_jobs(monkeypatch):

    configure_scheduler(monkeypatch)

    fake_scheduler = FakeScheduler()

    service = ReportScheduler(
        email_service=FakeEmailService(),
        scheduler=fake_scheduler,
    )

    service.start()
    service.start()

    assert fake_scheduler.add_job_calls == 1


def test_scheduler_does_not_start_when_disabled(monkeypatch):

    monkeypatch.setattr(
        settings,
        "report_scheduler_enabled",
        False,
    )

    fake_scheduler = FakeScheduler()

    service = ReportScheduler(
        email_service=FakeEmailService(),
        scheduler=fake_scheduler,
    )

    result = service.start()

    assert result is False
    assert fake_scheduler.running is False


def test_scheduler_requires_recipient(monkeypatch):

    configure_scheduler(monkeypatch)

    monkeypatch.setattr(
        settings,
        "report_recipient_email",
        None,
    )

    fake_scheduler = FakeScheduler()

    service = ReportScheduler(
        email_service=FakeEmailService(),
        scheduler=fake_scheduler,
    )

    result = service.start()

    assert result is False
    assert fake_scheduler.running is False


def test_scheduler_runs_report():

    email_service = FakeEmailService(result={"status": "sent"})

    service = ReportScheduler(
        email_service=email_service,
    )

    result = service.run_weekly_report()

    assert result["status"] == "sent"
    assert email_service.called is True


def test_scheduler_handles_failed_delivery():

    email_service = FakeEmailService(
        error=ReportEmailError(
            "Resend rejected the request.",
            delivery_uncertain=False,
        )
    )

    service = ReportScheduler(
        email_service=email_service,
    )

    result = service.run_weekly_report()

    assert result["status"] == "failed"


def test_scheduler_handles_uncertain_delivery():

    email_service = FakeEmailService(
        error=ReportEmailError(
            "Delivery outcome uncertain.",
            delivery_uncertain=True,
        )
    )

    service = ReportScheduler(
        email_service=email_service,
    )

    result = service.run_weekly_report()

    assert result["status"] == "delivery_unknown"


def test_scheduler_shutdown(monkeypatch):

    configure_scheduler(monkeypatch)

    fake_scheduler = FakeScheduler()

    service = ReportScheduler(
        email_service=FakeEmailService(),
        scheduler=fake_scheduler,
    )

    service.start()
    service.shutdown()

    assert fake_scheduler.running is False
    assert fake_scheduler.shutdown_calls == 1

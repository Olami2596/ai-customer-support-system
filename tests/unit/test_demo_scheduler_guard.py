from app.core.config import settings
from app.services.report_scheduler import ReportScheduler


class FakeScheduler:
    running = False

    def __init__(self):
        self.added = False

    def get_job(self, job_id):
        return None

    def add_job(self, *args, **kwargs):
        self.added = True

    def start(self):
        self.running = True


def test_scheduler_never_starts_in_demo_mode(monkeypatch):
    monkeypatch.setattr(settings, "demo_mode", True)
    monkeypatch.setattr(settings, "report_scheduler_enabled", True)
    monkeypatch.setattr(settings, "report_recipient_email", "admin@example.com")
    monkeypatch.setattr(settings, "resend_api_key", "configured-but-ignored")
    monkeypatch.setattr(settings, "sender_email", "reports@example.com")

    scheduler = FakeScheduler()
    service = ReportScheduler(scheduler=scheduler)

    assert service.start() is False
    assert scheduler.running is False
    assert scheduler.added is False

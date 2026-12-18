"""Celery application configuration for background jobs and scheduled tasks."""

import os

from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "library_backend.settings")

app = Celery("library_backend")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

app.conf.beat_schedule = {
    "check-overdue-loans-hourly": {
        "task": "apps.jobs.tasks.check_and_mark_overdue_loans",
        "schedule": crontab(minute=0),
    },
    "send-due-soon-reminders-daily": {
        "task": "apps.jobs.tasks.send_due_soon_reminders",
        "schedule": crontab(hour=8, minute=0),
    },
    "expire-ready-reservations-hourly": {
        "task": "apps.jobs.tasks.expire_ready_reservations",
        "schedule": crontab(minute=30),
    },
    "retry-failed-notifications-every-30m": {
        "task": "apps.jobs.tasks.retry_failed_notifications",
        "schedule": crontab(minute="*/30"),
    },
}

"""Celery & Cron background tasks for overdue loans, due reminders, reservation expiry, and notification retries."""

import logging
import time
from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.utils import timezone

from apps.circulation.models import Fine, Loan
from apps.circulation.services import assess_overdue_loans_batch, expire_ready_reservations_batch
from apps.notifications.models import Notification
from apps.notifications.services import (
    retry_failed_notifications as retry_notifications_service,
    send_due_reminder,
    send_overdue_alert,
)

from .models import JobExecutionLog

logger = logging.getLogger("apps.jobs")


def _execute_logged_job(job_name: str, fn, *, trigger_source: str = "celery_beat", triggered_by=None) -> dict:
    log_entry = JobExecutionLog.objects.create(
        job_name=job_name,
        trigger_source=trigger_source,
        triggered_by=triggered_by,
        status=JobExecutionLog.Status.RUNNING,
        started_at=timezone.now(),
    )
    start = time.perf_counter()
    try:
        summary = fn()
        elapsed = round((time.perf_counter() - start) * 1000, 2)
        log_entry.status = JobExecutionLog.Status.COMPLETED
        log_entry.finished_at = timezone.now()
        log_entry.duration_ms = elapsed
        log_entry.result_summary = summary
        log_entry.save(update_fields=["status", "finished_at", "duration_ms", "result_summary", "updated_at"])
        logger.info("Job '%s' completed in %.2fms: %s", job_name, elapsed, summary)
        return {"job_log_id": str(log_entry.id), "job_name": job_name, "status": log_entry.status, "summary": summary}
    except Exception as exc:
        elapsed = round((time.perf_counter() - start) * 1000, 2)
        log_entry.status = JobExecutionLog.Status.FAILED
        log_entry.finished_at = timezone.now()
        log_entry.duration_ms = elapsed
        log_entry.error_message = str(exc)
        log_entry.save(update_fields=["status", "finished_at", "duration_ms", "error_message", "updated_at"])
        logger.exception("Job '%s' failed after %.2fms", job_name, elapsed)
        raise


@shared_task(name="apps.jobs.tasks.check_and_mark_overdue_loans")
def check_and_mark_overdue_loans(trigger_source: str = "celery_beat", triggered_by=None) -> dict:
    def _run():
        batch = assess_overdue_loans_batch()
        alerts_sent = 0
        today_start = timezone.now().replace(hour=0, minute=0, second=0, microsecond=0)
        for loan in batch["loans"]:
            already_alerted = Notification.objects.filter(
                recipient_member=loan.member,
                notification_type=Notification.NotificationType.OVERDUE_ALERT,
                created_at__gte=today_start,
                metadata__loan_id=str(loan.id),
            ).exists()
            if not already_alerted:
                fine = Fine.objects.filter(loan=loan, reason=Fine.Reason.OVERDUE).first()
                delivered = send_overdue_alert(loan, fine_amount=fine.amount if fine else None)
                alerts_sent += len(delivered)
        return {
            "checked_overdue_loans": batch["checked_overdue_loans"],
            "newly_marked_overdue": batch["newly_marked_overdue"],
            "fines_created_or_updated": batch["fines_created_or_updated"],
            "alerts_sent": alerts_sent,
        }

    return _execute_logged_job("check_and_mark_overdue_loans", _run, trigger_source=trigger_source, triggered_by=triggered_by)


@shared_task(name="apps.jobs.tasks.send_due_soon_reminders")
def send_due_soon_reminders(days_ahead: int | None = None, trigger_source: str = "celery_beat", triggered_by=None) -> dict:
    def _run():
        window_days = days_ahead if days_ahead is not None else settings.LIBRARY_SETTINGS["DUE_SOON_REMINDER_DAYS"]
        now = timezone.now()
        cutoff = now + timedelta(days=window_days)
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

        due_loans = list(
            Loan.objects.select_related("book", "member", "member__user").filter(
                status=Loan.Status.ACTIVE,
                due_date__gte=now,
                due_date__lte=cutoff,
            )
        )
        reminders_sent = 0
        for loan in due_loans:
            already_sent = Notification.objects.filter(
                recipient_member=loan.member,
                notification_type=Notification.NotificationType.DUE_REMINDER,
                created_at__gte=today_start,
                metadata__loan_id=str(loan.id),
            ).exists()
            if not already_sent:
                delivered = send_due_reminder(loan)
                reminders_sent += len(delivered)
        return {
            "window_days": window_days,
            "loans_due_soon": len(due_loans),
            "reminders_sent": reminders_sent,
        }

    return _execute_logged_job("send_due_soon_reminders", _run, trigger_source=trigger_source, triggered_by=triggered_by)


@shared_task(name="apps.jobs.tasks.expire_ready_reservations")
def expire_ready_reservations(trigger_source: str = "celery_beat", triggered_by=None) -> dict:
    def _run():
        expired_count = expire_ready_reservations_batch()
        return {"expired_reservations": expired_count}

    return _execute_logged_job("expire_ready_reservations", _run, trigger_source=trigger_source, triggered_by=triggered_by)


@shared_task(name="apps.jobs.tasks.retry_failed_notifications")
def retry_failed_notifications(trigger_source: str = "celery_beat", triggered_by=None) -> dict:
    def _run():
        return retry_notifications_service(max_retries=3)

    return _execute_logged_job("retry_failed_notifications", _run, trigger_source=trigger_source, triggered_by=triggered_by)


JOB_REGISTRY = {
    "overdue": check_and_mark_overdue_loans,
    "reminders": send_due_soon_reminders,
    "reservations": expire_ready_reservations,
    "notifications": retry_failed_notifications,
}

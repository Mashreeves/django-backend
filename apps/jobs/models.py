"""ORM Model for Background Job Execution Audit & Observability."""

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.common.models import TimeStampedUUIDModel


class JobExecutionLog(TimeStampedUUIDModel):
    """Records every scheduled or manually triggered background job execution."""

    class Status(models.TextChoices):
        RUNNING = "running", "Running"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"

    class TriggerSource(models.TextChoices):
        CELERY_BEAT = "celery_beat", "Celery Beat"
        CRON = "cron", "System Cron"
        MANUAL_API = "manual_api", "Manual API"
        CLI = "cli", "Management Command"

    job_name = models.CharField(max_length=120, db_index=True)
    trigger_source = models.CharField(
        max_length=20,
        choices=TriggerSource.choices,
        default=TriggerSource.CELERY_BEAT,
        db_index=True,
    )
    triggered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="triggered_jobs",
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.RUNNING, db_index=True)
    started_at = models.DateTimeField(default=timezone.now, db_index=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    duration_ms = models.FloatField(default=0.0)
    result_summary = models.JSONField(default=dict, blank=True)
    error_message = models.TextField(blank=True)

    class Meta:
        db_table = "jobs_execution_log"
        ordering = ["-started_at"]
        indexes = [
            models.Index(fields=["job_name", "status"], name="idx_job_name_status"),
        ]

    def __str__(self) -> str:
        return f"Job({self.job_name} [{self.status}])"

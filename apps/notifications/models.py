"""ORM Model for Email, SMS, and In-App Notification Delivery Logs."""

from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedUUIDModel


class Notification(TimeStampedUUIDModel):
    """Logs outbound and in-app notifications with delivery status and provider responses."""

    class Channel(models.TextChoices):
        EMAIL = "email", "Email"
        SMS = "sms", "SMS"
        IN_APP = "in_app", "In-App"

    class NotificationType(models.TextChoices):
        DUE_REMINDER = "due_reminder", "Due Date Reminder"
        OVERDUE_ALERT = "overdue_alert", "Overdue Alert"
        PICKUP_NOTICE = "pickup_notice", "Reservation Pickup Notice"
        PAYMENT_RECEIPT = "payment_receipt", "Payment Receipt"
        WELCOME = "welcome", "Welcome"
        GENERAL = "general", "General"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"
        READ = "read", "Read"

    recipient_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="notifications",
    )
    recipient_member = models.ForeignKey(
        "members.Member",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="notifications",
    )
    channel = models.CharField(max_length=20, choices=Channel.choices, default=Channel.EMAIL, db_index=True)
    notification_type = models.CharField(
        max_length=30,
        choices=NotificationType.choices,
        default=NotificationType.GENERAL,
        db_index=True,
    )
    recipient_address = models.CharField(max_length=255, db_index=True)
    subject = models.CharField(max_length=255, blank=True)
    message = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    provider = models.CharField(max_length=64, blank=True)
    provider_response = models.JSONField(default=dict, blank=True)
    error_message = models.TextField(blank=True)
    retry_count = models.PositiveSmallIntegerField(default=0)
    sent_at = models.DateTimeField(null=True, blank=True, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "notifications_notification"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["recipient_user", "status"], name="idx_notif_user_status"),
            models.Index(fields=["channel", "status"], name="idx_notif_channel_status"),
            models.Index(fields=["notification_type", "created_at"], name="idx_notif_type_created"),
        ]

    def __str__(self) -> str:
        return f"Notification({self.channel}:{self.notification_type} -> {self.recipient_address} [{self.status}])"

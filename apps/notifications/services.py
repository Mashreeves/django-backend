"""Notification services: delivery orchestration, domain templates, and retry logic."""

import logging

from django.utils import timezone

from .backends import EmailDispatcher, SMSDispatcher
from .models import Notification

logger = logging.getLogger("apps.notifications")


def dispatch_notification(notification: Notification) -> Notification:
    """Dispatches a persisted Notification via Email, SMS, or In-App and records delivery status."""
    try:
        if notification.channel == Notification.Channel.EMAIL:
            result = EmailDispatcher().send(
                to_email=notification.recipient_address,
                subject=notification.subject,
                message=notification.message,
            )
            notification.provider = result.get("provider", "django.core.mail")
            notification.provider_response = result
        elif notification.channel == Notification.Channel.SMS:
            result = SMSDispatcher().send(
                phone_number=notification.recipient_address,
                message=notification.message,
            )
            notification.provider = result.get("provider", "sms_gateway")
            notification.provider_response = result
        else:
            notification.provider = "in_app"
            notification.provider_response = {"stored": True}

        notification.status = Notification.Status.SENT
        notification.sent_at = timezone.now()
        notification.error_message = ""
    except Exception as exc:
        logger.warning("Notification %s delivery failed: %s", notification.id, exc)
        notification.status = Notification.Status.FAILED
        notification.error_message = str(exc)
        notification.retry_count += 1

    notification.save(
        update_fields=[
            "status",
            "provider",
            "provider_response",
            "error_message",
            "retry_count",
            "sent_at",
            "updated_at",
        ]
    )
    return notification


def send_notification(
    *,
    channel: str,
    notification_type: str,
    recipient_address: str,
    subject: str,
    message: str,
    recipient_user=None,
    recipient_member=None,
    metadata: dict | None = None,
) -> Notification:
    """Creates a Notification audit log record and delivers it immediately."""
    notif = Notification.objects.create(
        recipient_user=recipient_user,
        recipient_member=recipient_member,
        channel=channel,
        notification_type=notification_type,
        recipient_address=recipient_address,
        subject=subject,
        message=message,
        metadata=metadata or {},
    )
    return dispatch_notification(notif)


def _send_multichannel(member, notification_type: str, subject: str, message: str, metadata: dict) -> list[Notification]:
    delivered = []
    user = member.user
    if user.email:
        delivered.append(
            send_notification(
                channel=Notification.Channel.EMAIL,
                notification_type=notification_type,
                recipient_address=user.email,
                subject=subject,
                message=message,
                recipient_user=user,
                recipient_member=member,
                metadata=metadata,
            )
        )
    phone = member.phone_number or user.phone_number
    if phone:
        delivered.append(
            send_notification(
                channel=Notification.Channel.SMS,
                notification_type=notification_type,
                recipient_address=phone,
                subject=subject,
                message=message,
                recipient_user=user,
                recipient_member=member,
                metadata=metadata,
            )
        )
    return delivered


def send_due_reminder(loan) -> list[Notification]:
    due_str = loan.due_date.strftime("%Y-%m-%d %H:%M UTC")
    subject = f"Reminder: '{loan.book.title}' is due soon"
    message = (
        f"Hello {loan.member.user.full_name}, your borrowed book '{loan.book.title}' "
        f"(ISBN {loan.book.isbn}) is due on {due_str}. Please return or renew on time to avoid overdue fines."
    )
    return _send_multichannel(
        loan.member,
        Notification.NotificationType.DUE_REMINDER,
        subject,
        message,
        {"loan_id": str(loan.id), "book_id": str(loan.book_id)},
    )


def send_overdue_alert(loan, fine_amount=None) -> list[Notification]:
    fine_text = f" Current overdue fine: KES {fine_amount:.2f}." if fine_amount is not None else ""
    subject = f"Overdue Alert: '{loan.book.title}'"
    message = (
        f"Hello {loan.member.user.full_name}, '{loan.book.title}' is {loan.overdue_days} day(s) overdue."
        f"{fine_text} Please return the book promptly to Kisii University Library."
    )
    return _send_multichannel(
        loan.member,
        Notification.NotificationType.OVERDUE_ALERT,
        subject,
        message,
        {"loan_id": str(loan.id), "book_id": str(loan.book_id), "overdue_days": loan.overdue_days},
    )


def send_pickup_notice(reservation) -> list[Notification]:
    exp_str = reservation.expires_at.strftime("%Y-%m-%d %H:%M UTC") if reservation.expires_at else "48 hours"
    subject = f"Pickup Notice: '{reservation.book.title}' is ready"
    message = (
        f"Hello {reservation.member.user.full_name}, your reserved book '{reservation.book.title}' "
        f"is ready for pickup at Kisii University Library until {exp_str}."
    )
    return _send_multichannel(
        reservation.member,
        Notification.NotificationType.PICKUP_NOTICE,
        subject,
        message,
        {"reservation_id": str(reservation.id), "book_id": str(reservation.book_id)},
    )


def send_payment_receipt(mpesa_tx) -> list[Notification]:
    subject = f"M-Pesa Payment Receipt: {mpesa_tx.mpesa_receipt_number or mpesa_tx.account_reference}"
    message = (
        f"Hello {mpesa_tx.member.user.full_name}, we received your M-Pesa payment of "
        f"{mpesa_tx.currency} {mpesa_tx.amount:.2f} (Receipt: {mpesa_tx.mpesa_receipt_number}). Thank you."
    )
    return _send_multichannel(
        mpesa_tx.member,
        Notification.NotificationType.PAYMENT_RECEIPT,
        subject,
        message,
        {"transaction_id": str(mpesa_tx.id), "receipt": mpesa_tx.mpesa_receipt_number},
    )


def retry_failed_notifications(max_retries: int = 3) -> dict:
    failed = list(Notification.objects.filter(status=Notification.Status.FAILED, retry_count__lt=max_retries))
    retried = 0
    succeeded = 0
    for notif in failed:
        retried += 1
        updated = dispatch_notification(notif)
        if updated.status == Notification.Status.SENT:
            succeeded += 1
    return {"retried": retried, "succeeded": succeeded}

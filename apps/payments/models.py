"""ORM Model for M-Pesa Daraja STK Push transactions and fine reconciliation."""

from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedUUIDModel


class MpesaTransaction(TimeStampedUUIDModel):
    """Tracks every M-Pesa STK Push request, asynchronous webhook callback, and fine reconciliation."""

    class Status(models.TextChoices):
        INITIATED = "initiated", "Initiated"
        PENDING = "pending", "Pending Callback"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"

    fine = models.ForeignKey(
        "circulation.Fine",
        on_delete=models.PROTECT,
        related_name="mpesa_transactions",
    )
    member = models.ForeignKey(
        "members.Member",
        on_delete=models.PROTECT,
        related_name="mpesa_transactions",
    )
    initiated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="initiated_mpesa_transactions",
    )
    phone_number = models.CharField(max_length=20, db_index=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=10, default="KES")
    account_reference = models.CharField(max_length=64, db_index=True)
    transaction_desc = models.CharField(max_length=255, blank=True)
    merchant_request_id = models.CharField(max_length=128, blank=True, db_index=True)
    checkout_request_id = models.CharField(max_length=128, unique=True, null=True, blank=True, db_index=True)
    mpesa_receipt_number = models.CharField(max_length=64, blank=True, db_index=True)
    result_code = models.IntegerField(null=True, blank=True)
    result_desc = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.INITIATED, db_index=True)
    reconciled = models.BooleanField(default=False, db_index=True)
    raw_request = models.JSONField(default=dict, blank=True)
    raw_callback = models.JSONField(default=dict, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "payments_mpesa_transaction"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["member", "status"], name="idx_mpesa_member_status"),
            models.Index(fields=["fine", "status"], name="idx_mpesa_fine_status"),
            models.Index(fields=["checkout_request_id", "reconciled"], name="idx_mpesa_chk_reconciled"),
        ]

    def __str__(self) -> str:
        return f"MpesaTx({self.checkout_request_id or self.id} KES {self.amount} [{self.status}])"

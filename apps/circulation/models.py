"""ORM Models for Circulation: Loan, Reservation (waitlist queue), and Fine."""

import math
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.common.models import TimeStampedUUIDModel


class Loan(TimeStampedUUIDModel):
    """Represents a book checkout/borrowing transaction."""

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        RETURNED = "returned", "Returned"
        OVERDUE = "overdue", "Overdue"
        LOST = "lost", "Lost"

    book = models.ForeignKey("catalog.Book", on_delete=models.PROTECT, related_name="loans")
    member = models.ForeignKey("members.Member", on_delete=models.PROTECT, related_name="loans")
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="issued_loans",
    )
    returned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="received_returns",
    )
    borrowed_at = models.DateTimeField(default=timezone.now, db_index=True)
    due_date = models.DateTimeField(db_index=True)
    returned_at = models.DateTimeField(null=True, blank=True)
    renewal_count = models.PositiveSmallIntegerField(default=0)
    max_renewals = models.PositiveSmallIntegerField(default=2)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    notes = models.TextField(blank=True)

    class Meta:
        db_table = "circulation_loan"
        ordering = ["-borrowed_at"]
        indexes = [
            models.Index(fields=["member", "status"], name="idx_loan_member_status"),
            models.Index(fields=["book", "status"], name="idx_loan_book_status"),
            models.Index(fields=["status", "due_date"], name="idx_loan_status_due"),
        ]

    def __str__(self) -> str:
        return f"Loan({self.book.title} -> {self.member.member_code} [{self.status}])"

    @property
    def is_overdue(self) -> bool:
        if self.status in (self.Status.RETURNED, self.Status.LOST):
            return False
        return timezone.now() > self.due_date

    @property
    def overdue_days(self) -> int:
        reference = self.returned_at or timezone.now()
        if reference <= self.due_date:
            return 0
        delta_seconds = (reference - self.due_date).total_seconds()
        return max(1, math.ceil(delta_seconds / 86400))


class Reservation(TimeStampedUUIDModel):
    """Represents a book hold / FIFO waitlist queue entry."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending in Queue"
        READY = "ready", "Ready for Pickup"
        FULFILLED = "fulfilled", "Fulfilled"
        CANCELLED = "cancelled", "Cancelled"
        EXPIRED = "expired", "Expired"

    book = models.ForeignKey("catalog.Book", on_delete=models.CASCADE, related_name="reservations")
    member = models.ForeignKey("members.Member", on_delete=models.CASCADE, related_name="reservations")
    queue_position = models.PositiveIntegerField(default=1, db_index=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    reserved_at = models.DateTimeField(default=timezone.now, db_index=True)
    notified_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True)
    notes = models.TextField(blank=True)

    class Meta:
        db_table = "circulation_reservation"
        ordering = ["queue_position", "reserved_at"]
        indexes = [
            models.Index(fields=["book", "status", "queue_position"], name="idx_res_book_status_pos"),
            models.Index(fields=["member", "status"], name="idx_res_member_status"),
        ]

    def __str__(self) -> str:
        return f"Reservation({self.book.title} #{self.queue_position} [{self.status}])"


class Fine(TimeStampedUUIDModel):
    """Represents overdue, damage, or lost-book financial penalties."""

    class Reason(models.TextChoices):
        OVERDUE = "overdue", "Overdue Return"
        DAMAGED = "damaged", "Damaged Book"
        LOST = "lost", "Lost Book"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        UNPAID = "unpaid", "Unpaid"
        PARTIALLY_PAID = "partially_paid", "Partially Paid"
        PAID = "paid", "Paid"
        WAIVED = "waived", "Waived"

    loan = models.ForeignKey(Loan, on_delete=models.SET_NULL, null=True, blank=True, related_name="fines")
    member = models.ForeignKey("members.Member", on_delete=models.PROTECT, related_name="fines")
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    paid_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    currency = models.CharField(max_length=10, default="KES")
    reason = models.CharField(max_length=20, choices=Reason.choices, default=Reason.OVERDUE, db_index=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.UNPAID, db_index=True)
    assessed_at = models.DateTimeField(default=timezone.now, db_index=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    waived_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="waived_fines",
    )
    waiver_reason = models.TextField(blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        db_table = "circulation_fine"
        ordering = ["-assessed_at"]
        indexes = [
            models.Index(fields=["member", "status"], name="idx_fine_member_status"),
            models.Index(fields=["loan", "reason"], name="idx_fine_loan_reason"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gte=0), name="chk_fine_amount_non_negative"),
            models.CheckConstraint(condition=Q(paid_amount__gte=0), name="chk_fine_paid_non_negative"),
        ]

    def __str__(self) -> str:
        return f"Fine({self.member.member_code} {self.currency} {self.amount} [{self.status}])"

    @property
    def balance_due(self) -> Decimal:
        if self.status in (self.Status.PAID, self.Status.WAIVED):
            return Decimal("0.00")
        return max(Decimal("0.00"), self.amount - self.paid_amount)

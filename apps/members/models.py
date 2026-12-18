"""ORM Model for Library Member profiles and lifecycle state."""

import secrets

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.common.models import TimeStampedUUIDModel


class Member(TimeStampedUUIDModel):
    """Library member profile linked 1:1 with a User account."""

    class MemberType(models.TextChoices):
        STUDENT = "student", "Student"
        FACULTY = "faculty", "Faculty"
        STAFF = "staff", "University Staff"
        PUBLIC = "public", "External / Public"

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        SUSPENDED = "suspended", "Suspended"
        EXPIRED = "expired", "Expired"
        GRADUATED = "graduated", "Graduated"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="member_profile",
    )
    member_code = models.CharField(max_length=32, unique=True, db_index=True, blank=True)
    reg_no = models.CharField(max_length=50, blank=True, null=True, unique=True, db_index=True)
    member_type = models.CharField(
        max_length=20,
        choices=MemberType.choices,
        default=MemberType.STUDENT,
        db_index=True,
    )
    faculty = models.CharField(max_length=150, blank=True)
    department = models.CharField(max_length=150, blank=True)
    phone_number = models.CharField(max_length=25, blank=True)
    address = models.TextField(blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE,
        db_index=True,
    )
    max_borrow_limit = models.PositiveSmallIntegerField(default=5)
    loan_period_days = models.PositiveSmallIntegerField(default=14)
    verified_with_registry = models.BooleanField(default=False, db_index=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    membership_expires_at = models.DateTimeField(null=True, blank=True)
    suspension_reason = models.TextField(blank=True)

    class Meta:
        db_table = "members_member"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "member_type"], name="idx_member_status_type"),
            models.Index(fields=["reg_no", "status"], name="idx_member_regno_status"),
        ]

    def __str__(self) -> str:
        return f"{self.member_code} - {self.user.full_name}"

    @staticmethod
    def generate_member_code() -> str:
        year = timezone.now().year
        return f"KUL-{year}-{secrets.token_hex(3).upper()}"

    @property
    def is_expired(self) -> bool:
        return bool(self.membership_expires_at and timezone.now() >= self.membership_expires_at)

    def save(self, *args, **kwargs):
        if not self.member_code:
            code = self.generate_member_code()
            while Member.objects.exclude(pk=self.pk).filter(member_code=code).exists():
                code = self.generate_member_code()
            self.member_code = code
        if not self.phone_number and self.user_id and self.user.phone_number:
            self.phone_number = self.user.phone_number
        if not self.reg_no and self.user_id and self.user.reg_no:
            self.reg_no = self.user.reg_no
        super().save(*args, **kwargs)

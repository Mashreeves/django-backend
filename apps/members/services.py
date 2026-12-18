"""Domain services for Member registration, lifecycle transitions, and borrow eligibility."""

from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.common.exceptions import BusinessRuleError, ConflictError

from .models import Member

MEMBER_TYPE_DEFAULTS = {
    Member.MemberType.STUDENT: {"max_borrow_limit": 5, "loan_period_days": 14, "validity_days": 365},
    Member.MemberType.FACULTY: {"max_borrow_limit": 10, "loan_period_days": 28, "validity_days": 730},
    Member.MemberType.STAFF: {"max_borrow_limit": 7, "loan_period_days": 21, "validity_days": 730},
    Member.MemberType.PUBLIC: {"max_borrow_limit": 3, "loan_period_days": 14, "validity_days": 180},
}


@transaction.atomic
def register_member(
    *,
    user: User | None = None,
    email: str | None = None,
    password: str | None = None,
    first_name: str = "",
    last_name: str = "",
    reg_no: str | None = None,
    member_type: str = Member.MemberType.STUDENT,
    faculty: str = "",
    department: str = "",
    phone_number: str = "",
    address: str = "",
    max_borrow_limit: int | None = None,
    loan_period_days: int | None = None,
) -> Member:
    """Registers a new library member atomically, creating a User account if needed."""
    if user is None:
        if not email:
            raise BusinessRuleError("Either an existing user or email must be provided.", code="MISSING_USER_INFO")
        if User.objects.filter(email__iexact=email).exists():
            raise ConflictError("A user with this email already exists.", code="EMAIL_ALREADY_EXISTS")
        user = User.objects.create_user(
            email=email,
            password=password or "ChangeMe123!",
            first_name=first_name,
            last_name=last_name,
            reg_no=reg_no,
            phone_number=phone_number,
            role=User.Role.MEMBER,
        )
    elif hasattr(user, "member_profile"):
        raise ConflictError("This user already has a library member profile.", code="MEMBER_ALREADY_EXISTS")

    defaults = MEMBER_TYPE_DEFAULTS.get(member_type, MEMBER_TYPE_DEFAULTS[Member.MemberType.STUDENT])
    member = Member.objects.create(
        user=user,
        reg_no=reg_no or user.reg_no,
        member_type=member_type,
        faculty=faculty,
        department=department,
        phone_number=phone_number or user.phone_number,
        address=address,
        max_borrow_limit=max_borrow_limit if max_borrow_limit is not None else defaults["max_borrow_limit"],
        loan_period_days=loan_period_days if loan_period_days is not None else defaults["loan_period_days"],
        membership_expires_at=timezone.now() + timedelta(days=defaults["validity_days"]),
    )
    return member


@transaction.atomic
def suspend_member(member: Member, reason: str = "") -> Member:
    member.status = Member.Status.SUSPENDED
    member.suspension_reason = reason
    member.save(update_fields=["status", "suspension_reason", "updated_at"])
    return member


@transaction.atomic
def activate_member(member: Member, extend_days: int | None = None) -> Member:
    member.status = Member.Status.ACTIVE
    member.suspension_reason = ""
    if extend_days:
        base_dt = (
            member.membership_expires_at
            if member.membership_expires_at and member.membership_expires_at > timezone.now()
            else timezone.now()
        )
        member.membership_expires_at = base_dt + timedelta(days=extend_days)
    member.save(update_fields=["status", "suspension_reason", "membership_expires_at", "updated_at"])
    return member


def get_member_eligibility(member: Member) -> dict:
    """Computes real-time borrowing eligibility against business rules."""
    reasons = []
    if member.status != Member.Status.ACTIVE:
        reasons.append(f"Membership status is '{member.status}'.")
    if member.is_expired:
        reasons.append("Membership has expired.")

    active_loans_count = 0
    overdue_loans_count = 0
    if hasattr(member, "loans"):
        active_loans_count = member.loans.filter(status__in=["active", "overdue"]).count()
        overdue_loans_count = member.loans.filter(status="overdue").count()

    if active_loans_count >= member.max_borrow_limit:
        reasons.append(f"Borrow limit reached ({active_loans_count}/{member.max_borrow_limit}).")
    if overdue_loans_count > 0:
        reasons.append(f"Member has {overdue_loans_count} overdue loan(s).")

    unpaid_fines_total = Decimal("0.00")
    if hasattr(member, "fines"):
        for fine in member.fines.filter(status__in=["unpaid", "partially_paid"]):
            unpaid_fines_total += fine.balance_due

    max_unpaid = Decimal(str(settings.LIBRARY_SETTINGS["MAX_UNPAID_FINE_BLOCK_KES"]))
    if unpaid_fines_total > max_unpaid:
        reasons.append(f"Unpaid fines (KES {unpaid_fines_total:.2f}) exceed maximum allowed (KES {max_unpaid:.2f}).")

    return {
        "member_id": str(member.id),
        "member_code": member.member_code,
        "status": member.status,
        "eligible": len(reasons) == 0,
        "active_loans_count": active_loans_count,
        "overdue_loans_count": overdue_loans_count,
        "max_borrow_limit": member.max_borrow_limit,
        "remaining_borrow_allowance": max(0, member.max_borrow_limit - active_loans_count),
        "unpaid_fines_total": f"{unpaid_fines_total:.2f}",
        "reasons": reasons,
    }

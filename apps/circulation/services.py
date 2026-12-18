"""Atomic domain services for borrowing, returning, renewing, reservations, and fines."""

from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from apps.catalog.models import Book
from apps.common.exceptions import BusinessRuleError, ConflictError, ResourceNotFoundError
from apps.members.models import Member
from apps.members.services import get_member_eligibility

from .models import Fine, Loan, Reservation


def _notify_pickup_if_available(reservation: Reservation):
    """Best-effort hook to send pickup notice once apps.notifications is installed."""
    try:
        from apps.notifications.services import send_pickup_notice

        send_pickup_notice(reservation)
    except Exception:
        pass


def _rebalance_waitlist(book: Book):
    """Re-indexes PENDING reservations sequentially (1, 2, 3...) in FIFO order."""
    pending = list(
        Reservation.objects.select_for_update()
        .filter(book=book, status=Reservation.Status.PENDING)
        .order_by("reserved_at", "created_at")
    )
    for idx, res in enumerate(pending, start=1):
        if res.queue_position != idx:
            res.queue_position = idx
            res.save(update_fields=["queue_position", "updated_at"])


def _promote_next_reservation_or_release_copy(book: Book) -> Reservation | None:
    """
    Called inside transaction.atomic() with locked `book` when a copy becomes free.
    Either assigns the copy to the first PENDING reservation (status=READY) or increments available_copies.
    """
    next_res = (
        Reservation.objects.select_for_update()
        .filter(book=book, status=Reservation.Status.PENDING)
        .order_by("queue_position", "reserved_at")
        .first()
    )
    if next_res is not None:
        pickup_hours = settings.LIBRARY_SETTINGS["RESERVATION_PICKUP_HOURS"]
        now = timezone.now()
        next_res.status = Reservation.Status.READY
        next_res.queue_position = 1
        next_res.notified_at = now
        next_res.expires_at = now + timedelta(hours=pickup_hours)
        next_res.save(update_fields=["status", "queue_position", "notified_at", "expires_at", "updated_at"])
        _rebalance_waitlist(book)
        book.sync_status()
        book.save(update_fields=["status", "updated_at"])
        transaction.on_commit(lambda r=next_res: _notify_pickup_if_available(r))
        return next_res

    if book.available_copies < book.total_copies:
        book.available_copies += 1
        book.sync_status()
        book.save(update_fields=["available_copies", "status", "updated_at"])
    return None


def calculate_overdue_fine_amount(loan: Loan) -> Decimal:
    days = loan.overdue_days
    if days <= 0:
        return Decimal("0.00")
    daily_rate = Decimal(str(settings.LIBRARY_SETTINGS["DAILY_OVERDUE_FINE_KES"]))
    return (daily_rate * Decimal(days)).quantize(Decimal("0.01"))


@transaction.atomic
def borrow_book(*, book_id, member: Member, issued_by=None, loan_days: int | None = None, notes: str = "") -> Loan:
    """Atomically borrows a book, checking member eligibility, copy availability, and reservations."""
    try:
        book = Book.objects.select_for_update().get(pk=book_id)
    except Book.DoesNotExist as exc:
        raise ResourceNotFoundError("Book not found.", code="BOOK_NOT_FOUND") from exc

    if book.status in (Book.Status.ARCHIVED, Book.Status.MAINTENANCE):
        raise BusinessRuleError(f"Book cannot be borrowed while in '{book.status}' status.", code="BOOK_UNAVAILABLE")

    eligibility = get_member_eligibility(member)
    if not eligibility["eligible"]:
        raise BusinessRuleError(
            "Member is not eligible to borrow books.",
            code="MEMBER_INELIGIBLE",
            extra_details={"reasons": eligibility["reasons"]},
        )

    if Loan.objects.filter(book=book, member=member, status__in=[Loan.Status.ACTIVE, Loan.Status.OVERDUE]).exists():
        raise ConflictError("Member already has an active loan for this book.", code="DUPLICATE_ACTIVE_LOAN")

    ready_res = (
        Reservation.objects.select_for_update()
        .filter(book=book, member=member, status=Reservation.Status.READY)
        .first()
    )

    if ready_res is not None:
        # Copy was already reserved/held when promoted to READY
        ready_res.status = Reservation.Status.FULFILLED
        ready_res.save(update_fields=["status", "updated_at"])
    else:
        if book.available_copies <= 0:
            raise ConflictError(
                "No available copies of this book. You may place a reservation instead.",
                code="NO_COPIES_AVAILABLE",
            )
        book.available_copies -= 1
        book.sync_status()
        book.save(update_fields=["available_copies", "status", "updated_at"])

    days = loan_days or member.loan_period_days or settings.LIBRARY_SETTINGS["DEFAULT_LOAN_DAYS"]
    now = timezone.now()
    loan = Loan.objects.create(
        book=book,
        member=member,
        issued_by=issued_by,
        borrowed_at=now,
        due_date=now + timedelta(days=days),
        max_renewals=settings.LIBRARY_SETTINGS["DEFAULT_MAX_RENEWALS"],
        status=Loan.Status.ACTIVE,
        notes=notes,
    )
    return loan


@transaction.atomic
def return_book(*, loan: Loan, returned_to=None, condition: str = "good", damage_fee: Decimal | None = None, notes: str = "") -> dict:
    """Atomically returns a borrowed book, computes overdue/damage fines, and promotes reservation queue."""
    loan = Loan.objects.select_for_update().select_related("book", "member").get(pk=loan.pk)
    if loan.status == Loan.Status.RETURNED:
        raise ConflictError("This loan has already been returned.", code="LOAN_ALREADY_RETURNED")

    book = Book.objects.select_for_update().get(pk=loan.book_id)
    now = timezone.now()
    loan.returned_at = now
    loan.returned_to = returned_to
    loan.status = Loan.Status.LOST if condition == "lost" else Loan.Status.RETURNED
    if notes:
        loan.notes = f"{loan.notes}\n{notes}".strip()
    loan.save(update_fields=["returned_at", "returned_to", "status", "notes", "updated_at"])

    created_fines = []
    overdue_amount = calculate_overdue_fine_amount(loan)
    if overdue_amount > Decimal("0.00"):
        existing_fine = Fine.objects.filter(loan=loan, reason=Fine.Reason.OVERDUE).first()
        if existing_fine:
            if existing_fine.status not in (Fine.Status.PAID, Fine.Status.WAIVED):
                existing_fine.amount = overdue_amount
                existing_fine.save(update_fields=["amount", "updated_at"])
            created_fines.append(existing_fine)
        else:
            created_fines.append(
                Fine.objects.create(
                    loan=loan,
                    member=loan.member,
                    amount=overdue_amount,
                    reason=Fine.Reason.OVERDUE,
                    notes=f"Auto-assessed overdue fine ({loan.overdue_days} day(s) late).",
                )
            )

    if condition in ("damaged", "lost") and damage_fee and damage_fee > Decimal("0.00"):
        reason = Fine.Reason.LOST if condition == "lost" else Fine.Reason.DAMAGED
        created_fines.append(
            Fine.objects.create(
                loan=loan,
                member=loan.member,
                amount=damage_fee,
                reason=reason,
                notes=notes or f"Book returned in {condition} condition.",
            )
        )

    promoted_reservation = None
    if condition != "lost":
        promoted_reservation = _promote_next_reservation_or_release_copy(book)
    else:
        if book.total_copies > 0:
            book.total_copies -= 1
            book.sync_status()
            book.save(update_fields=["total_copies", "status", "updated_at"])

    return {
        "loan": loan,
        "fines": created_fines,
        "promoted_reservation": promoted_reservation,
    }


@transaction.atomic
def renew_loan(*, loan: Loan, extra_days: int | None = None) -> Loan:
    """Renews an active non-overdue loan if renewal quota allows and no waitlist exists."""
    loan = Loan.objects.select_for_update().select_related("book", "member").get(pk=loan.pk)
    if loan.status != Loan.Status.ACTIVE:
        raise BusinessRuleError(f"Only active loans can be renewed (current status: '{loan.status}').", code="LOAN_NOT_RENEWABLE")
    if loan.is_overdue:
        raise BusinessRuleError("Overdue loans cannot be renewed; please return the book.", code="LOAN_OVERDUE")
    if loan.renewal_count >= loan.max_renewals:
        raise BusinessRuleError(
            f"Maximum renewal limit ({loan.max_renewals}) reached.",
            code="MAX_RENEWALS_REACHED",
        )
    if loan.member.status != Member.Status.ACTIVE:
        raise BusinessRuleError("Suspended or inactive members cannot renew loans.", code="MEMBER_INACTIVE")
    if Reservation.objects.filter(book=loan.book, status=Reservation.Status.PENDING).exists():
        raise ConflictError(
            "Cannot renew because other members are waiting in the reservation queue.",
            code="RESERVATION_WAITLIST_CONFLICT",
        )

    days = extra_days or loan.member.loan_period_days or settings.LIBRARY_SETTINGS["DEFAULT_LOAN_DAYS"]
    loan.due_date = loan.due_date + timedelta(days=days)
    loan.renewal_count += 1
    loan.save(update_fields=["due_date", "renewal_count", "updated_at"])
    return loan


@transaction.atomic
def create_reservation(*, book_id, member: Member, notes: str = "") -> Reservation:
    """Places a reservation hold or joins the FIFO waitlist queue for a book."""
    try:
        book = Book.objects.select_for_update().get(pk=book_id)
    except Book.DoesNotExist as exc:
        raise ResourceNotFoundError("Book not found.", code="BOOK_NOT_FOUND") from exc

    if member.status != Member.Status.ACTIVE or member.is_expired:
        raise BusinessRuleError("Only active, unexpired members can place reservations.", code="MEMBER_INELIGIBLE")

    if Loan.objects.filter(book=book, member=member, status__in=[Loan.Status.ACTIVE, Loan.Status.OVERDUE]).exists():
        raise ConflictError("Member already currently holds an active loan for this book.", code="ALREADY_BORROWED")

    if Reservation.objects.filter(
        book=book,
        member=member,
        status__in=[Reservation.Status.PENDING, Reservation.Status.READY],
    ).exists():
        raise ConflictError("Member already has an active reservation for this book.", code="DUPLICATE_RESERVATION")

    now = timezone.now()
    if book.available_copies > 0 and book.status == Book.Status.AVAILABLE:
        book.available_copies -= 1
        book.sync_status()
        book.save(update_fields=["available_copies", "status", "updated_at"])
        pickup_hours = settings.LIBRARY_SETTINGS["RESERVATION_PICKUP_HOURS"]
        reservation = Reservation.objects.create(
            book=book,
            member=member,
            queue_position=1,
            status=Reservation.Status.READY,
            reserved_at=now,
            notified_at=now,
            expires_at=now + timedelta(hours=pickup_hours),
            notes=notes,
        )
        transaction.on_commit(lambda r=reservation: _notify_pickup_if_available(r))
        return reservation

    max_pos = (
        Reservation.objects.filter(book=book, status=Reservation.Status.PENDING).aggregate(m=Max("queue_position"))["m"]
        or 0
    )
    return Reservation.objects.create(
        book=book,
        member=member,
        queue_position=max_pos + 1,
        status=Reservation.Status.PENDING,
        reserved_at=now,
        notes=notes,
    )


@transaction.atomic
def cancel_reservation(*, reservation: Reservation) -> Reservation:
    """Cancels a pending or ready reservation and promotes next waiter or releases copy."""
    reservation = Reservation.objects.select_for_update().select_related("book").get(pk=reservation.pk)
    if reservation.status not in (Reservation.Status.PENDING, Reservation.Status.READY):
        raise BusinessRuleError(
            f"Cannot cancel reservation in '{reservation.status}' status.",
            code="RESERVATION_NOT_CANCELLABLE",
        )

    was_ready = reservation.status == Reservation.Status.READY
    book = Book.objects.select_for_update().get(pk=reservation.book_id)

    reservation.status = Reservation.Status.CANCELLED
    reservation.save(update_fields=["status", "updated_at"])

    if was_ready:
        _promote_next_reservation_or_release_copy(book)
    else:
        _rebalance_waitlist(book)

    return reservation


@transaction.atomic
def expire_ready_reservations_batch() -> int:
    """Expires READY reservations past their pickup deadline and promotes the next member in queue."""
    now = timezone.now()
    expired_ids = list(
        Reservation.objects.filter(status=Reservation.Status.READY, expires_at__lte=now).values_list("id", flat=True)
    )
    count = 0
    for res_id in expired_ids:
        res = Reservation.objects.select_for_update().select_related("book").get(pk=res_id)
        if res.status != Reservation.Status.READY:
            continue
        book = Book.objects.select_for_update().get(pk=res.book_id)
        res.status = Reservation.Status.EXPIRED
        res.save(update_fields=["status", "updated_at"])
        _promote_next_reservation_or_release_copy(book)
        count += 1
    return count


@transaction.atomic
def assess_overdue_loans_batch() -> dict:
    """Marks overdue loans and assesses/updates their overdue fines."""
    now = timezone.now()
    overdue_loans = list(
        Loan.objects.select_for_update()
        .select_related("book", "member", "member__user")
        .filter(status__in=[Loan.Status.ACTIVE, Loan.Status.OVERDUE], due_date__lt=now)
    )
    newly_overdue = 0
    fines_updated = 0
    for loan in overdue_loans:
        if loan.status == Loan.Status.ACTIVE:
            loan.status = Loan.Status.OVERDUE
            loan.save(update_fields=["status", "updated_at"])
            newly_overdue += 1
        amount = calculate_overdue_fine_amount(loan)
        if amount > Decimal("0.00"):
            fine = Fine.objects.filter(loan=loan, reason=Fine.Reason.OVERDUE).first()
            if fine is None:
                Fine.objects.create(
                    loan=loan,
                    member=loan.member,
                    amount=amount,
                    reason=Fine.Reason.OVERDUE,
                    notes=f"Scheduled overdue fine assessment ({loan.overdue_days} day(s) overdue).",
                )
                fines_updated += 1
            elif fine.status in (Fine.Status.UNPAID, Fine.Status.PARTIALLY_PAID) and fine.amount != amount:
                fine.amount = amount
                fine.save(update_fields=["amount", "updated_at"])
                fines_updated += 1
    return {
        "checked_overdue_loans": len(overdue_loans),
        "newly_marked_overdue": newly_overdue,
        "fines_created_or_updated": fines_updated,
        "loans": overdue_loans,
    }


@transaction.atomic
def record_fine_payment(*, fine: Fine, amount: Decimal, reference: str = "", notes: str = "") -> Fine:
    """Atomically reconciles a payment against a Fine (used by staff payments and M-Pesa webhooks)."""
    fine = Fine.objects.select_for_update().get(pk=fine.pk)
    if fine.status in (Fine.Status.PAID, Fine.Status.WAIVED):
        raise ConflictError(f"Fine is already '{fine.status}'.", code="FINE_ALREADY_SETTLED")
    if amount <= Decimal("0.00"):
        raise BusinessRuleError("Payment amount must be greater than zero.", code="INVALID_PAYMENT_AMOUNT")

    fine.paid_amount = (fine.paid_amount + amount).quantize(Decimal("0.01"))
    if fine.paid_amount >= fine.amount:
        fine.paid_amount = fine.amount
        fine.status = Fine.Status.PAID
        fine.paid_at = timezone.now()
    else:
        fine.status = Fine.Status.PARTIALLY_PAID

    extra_note = f"Payment {fine.currency} {amount:.2f}"
    if reference:
        extra_note += f" (Ref: {reference})"
    if notes:
        extra_note += f" - {notes}"
    fine.notes = f"{fine.notes}\n{extra_note}".strip()
    fine.save(update_fields=["paid_amount", "status", "paid_at", "notes", "updated_at"])
    return fine


@transaction.atomic
def waive_fine(*, fine: Fine, waived_by, reason: str = "") -> Fine:
    fine = Fine.objects.select_for_update().get(pk=fine.pk)
    if fine.status == Fine.Status.PAID:
        raise ConflictError("Cannot waive a fine that has already been paid.", code="FINE_ALREADY_PAID")
    fine.status = Fine.Status.WAIVED
    fine.waived_by = waived_by
    fine.waiver_reason = reason
    fine.save(update_fields=["status", "waived_by", "waiver_reason", "updated_at"])
    return fine

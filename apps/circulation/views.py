"""DRF ViewSets for Loans, Reservations, and Fines."""

from decimal import Decimal

from django.db.models import Sum
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import IsLibrarianOrAdmin, IsOwnerOrStaff
from apps.common.exceptions import BusinessRuleError
from apps.members.models import Member

from .models import Fine, Loan, Reservation
from .serializers import (
    FinePaySerializer,
    FineSerializer,
    FineWaiveSerializer,
    LoanBorrowSerializer,
    LoanRenewSerializer,
    LoanReturnSerializer,
    LoanSerializer,
    ReservationCreateSerializer,
    ReservationSerializer,
)
from .services import (
    borrow_book,
    cancel_reservation,
    create_reservation,
    record_fine_payment,
    renew_loan,
    return_book,
    waive_fine,
)


def _resolve_target_member(request, provided_member: Member | None) -> Member:
    if request.user.is_library_staff:
        if provided_member is not None:
            return provided_member
        own = getattr(request.user, "member_profile", None)
        if own is not None:
            return own
        raise BusinessRuleError("member_id is required when acting on behalf of a member.", code="MEMBER_REQUIRED")
    own = Member.objects.filter(user=request.user).first()
    if own is None:
        raise BusinessRuleError(
            "You must register a library member profile before borrowing or reserving books.",
            code="MEMBER_PROFILE_REQUIRED",
        )
    return own


@extend_schema_view(
    list=extend_schema(tags=["Circulation - Loans"], summary="List loans"),
    retrieve=extend_schema(tags=["Circulation - Loans"], summary="Retrieve loan details"),
)
class LoanViewSet(viewsets.ModelViewSet):
    queryset = Loan.objects.select_related("book", "member", "member__user").all()
    serializer_class = LoanSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]
    http_method_names = ["get", "post", "head", "options"]
    filterset_fields = ["status", "book", "member"]
    search_fields = ["book__title", "book__isbn", "member__member_code", "member__reg_no"]
    ordering_fields = ["borrowed_at", "due_date", "returned_at"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Loan.objects.none()
        qs = Loan.objects.select_related("book", "member", "member__user")
        if self.request.user.is_library_staff:
            return qs
        return qs.filter(member__user=self.request.user)

    @extend_schema(
        tags=["Circulation - Loans"],
        summary="Borrow a book (checkout)",
        request=LoanBorrowSerializer,
        responses={201: LoanSerializer},
    )
    def create(self, request, *args, **kwargs):
        serializer = LoanBorrowSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        member = _resolve_target_member(request, serializer.validated_data.get("member_id"))
        loan = borrow_book(
            book_id=serializer.validated_data["book_id"].id,
            member=member,
            issued_by=request.user,
            loan_days=serializer.validated_data.get("loan_days"),
            notes=serializer.validated_data.get("notes", ""),
        )
        return Response(LoanSerializer(loan).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        tags=["Circulation - Loans"],
        summary="Return a borrowed book",
        request=LoanReturnSerializer,
        responses={200: LoanSerializer},
    )
    @action(detail=True, methods=["post"], url_path="return")
    def return_loan(self, request, pk=None):
        loan = self.get_object()
        serializer = LoanReturnSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = return_book(
            loan=loan,
            returned_to=request.user,
            condition=serializer.validated_data["condition"],
            damage_fee=serializer.validated_data.get("damage_fee"),
            notes=serializer.validated_data.get("notes", ""),
        )
        return Response(
            {
                "loan": LoanSerializer(result["loan"]).data,
                "fines": FineSerializer(result["fines"], many=True).data,
                "promoted_reservation": (
                    ReservationSerializer(result["promoted_reservation"]).data
                    if result["promoted_reservation"]
                    else None
                ),
            },
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        tags=["Circulation - Loans"],
        summary="Renew an active loan",
        request=LoanRenewSerializer,
        responses={200: LoanSerializer},
    )
    @action(detail=True, methods=["post"])
    def renew(self, request, pk=None):
        loan = self.get_object()
        serializer = LoanRenewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = renew_loan(loan=loan, extra_days=serializer.validated_data.get("extra_days"))
        return Response(LoanSerializer(updated).data, status=status.HTTP_200_OK)

    @extend_schema(tags=["Circulation - Loans"], summary="List overdue loans")
    @action(detail=False, methods=["get"])
    def overdue(self, request):
        from django.utils import timezone

        qs = self.get_queryset().filter(
            status__in=[Loan.Status.ACTIVE, Loan.Status.OVERDUE],
            due_date__lt=timezone.now(),
        )
        page = self.paginate_queryset(qs)
        if page is not None:
            return self.get_paginated_response(LoanSerializer(page, many=True).data)
        return Response(LoanSerializer(qs, many=True).data)


@extend_schema_view(
    list=extend_schema(tags=["Circulation - Reservations"], summary="List book reservations"),
    retrieve=extend_schema(tags=["Circulation - Reservations"], summary="Retrieve reservation details"),
)
class ReservationViewSet(viewsets.ModelViewSet):
    queryset = Reservation.objects.select_related("book", "member", "member__user").all()
    serializer_class = ReservationSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]
    http_method_names = ["get", "post", "head", "options"]
    filterset_fields = ["status", "book", "member"]
    search_fields = ["book__title", "book__isbn", "member__member_code"]
    ordering_fields = ["queue_position", "reserved_at", "expires_at"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Reservation.objects.none()
        qs = Reservation.objects.select_related("book", "member", "member__user")
        if self.request.user.is_library_staff:
            return qs
        return qs.filter(member__user=self.request.user)

    @extend_schema(
        tags=["Circulation - Reservations"],
        summary="Reserve a book or join waitlist queue",
        request=ReservationCreateSerializer,
        responses={201: ReservationSerializer},
    )
    def create(self, request, *args, **kwargs):
        serializer = ReservationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        member = _resolve_target_member(request, serializer.validated_data.get("member_id"))
        reservation = create_reservation(
            book_id=serializer.validated_data["book_id"].id,
            member=member,
            notes=serializer.validated_data.get("notes", ""),
        )
        return Response(ReservationSerializer(reservation).data, status=status.HTTP_201_CREATED)

    @extend_schema(tags=["Circulation - Reservations"], summary="Cancel a reservation", responses={200: ReservationSerializer})
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        reservation = self.get_object()
        updated = cancel_reservation(reservation=reservation)
        return Response(ReservationSerializer(updated).data)

    @extend_schema(
        tags=["Circulation - Reservations"],
        summary="Fulfill a READY reservation by converting it into a Loan (Staff)",
        responses={201: LoanSerializer},
    )
    @action(detail=True, methods=["post"], permission_classes=[IsLibrarianOrAdmin])
    def fulfill(self, request, pk=None):
        reservation = self.get_object()
        if reservation.status != Reservation.Status.READY:
            raise BusinessRuleError(
                "Only reservations with status 'ready' can be fulfilled.",
                code="RESERVATION_NOT_READY",
            )
        loan = borrow_book(book_id=reservation.book_id, member=reservation.member, issued_by=request.user)
        return Response(LoanSerializer(loan).data, status=status.HTTP_201_CREATED)


@extend_schema_view(
    list=extend_schema(tags=["Circulation - Fines"], summary="List fines"),
    retrieve=extend_schema(tags=["Circulation - Fines"], summary="Retrieve fine details"),
    create=extend_schema(tags=["Circulation - Fines"], summary="Assess a manual fine (Staff)"),
)
class FineViewSet(viewsets.ModelViewSet):
    queryset = Fine.objects.select_related("loan", "member", "member__user").all()
    serializer_class = FineSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]
    http_method_names = ["get", "post", "head", "options"]
    filterset_fields = ["status", "reason", "member", "loan"]
    search_fields = ["member__member_code", "member__reg_no", "notes"]
    ordering_fields = ["assessed_at", "amount", "status"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Fine.objects.none()
        qs = Fine.objects.select_related("loan", "member", "member__user")
        if self.request.user.is_library_staff:
            return qs
        return qs.filter(member__user=self.request.user)

    def get_permissions(self):
        if self.action in ("create", "pay", "waive"):
            return [IsLibrarianOrAdmin()]
        return [permissions.IsAuthenticated(), IsOwnerOrStaff()]

    @extend_schema(
        tags=["Circulation - Fines"],
        summary="Record direct payment against a fine (Staff)",
        request=FinePaySerializer,
        responses={200: FineSerializer},
    )
    @action(detail=True, methods=["post"])
    def pay(self, request, pk=None):
        fine = self.get_object()
        serializer = FinePaySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = record_fine_payment(
            fine=fine,
            amount=serializer.validated_data["amount"],
            reference=serializer.validated_data.get("reference", ""),
            notes=serializer.validated_data.get("notes", ""),
        )
        return Response(FineSerializer(updated).data)

    @extend_schema(
        tags=["Circulation - Fines"],
        summary="Waive a fine (Staff)",
        request=FineWaiveSerializer,
        responses={200: FineSerializer},
    )
    @action(detail=True, methods=["post"])
    def waive(self, request, pk=None):
        fine = self.get_object()
        serializer = FineWaiveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = waive_fine(fine=fine, waived_by=request.user, reason=serializer.validated_data.get("reason", ""))
        return Response(FineSerializer(updated).data)

    @extend_schema(tags=["Circulation - Fines"], summary="Summary totals of fines")
    @action(detail=False, methods=["get"])
    def summary(self, request):
        qs = self.get_queryset()
        total_assessed = qs.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
        total_paid = qs.aggregate(total=Sum("paid_amount"))["total"] or Decimal("0.00")
        unpaid_balance = sum((f.balance_due for f in qs.filter(status__in=[Fine.Status.UNPAID, Fine.Status.PARTIALLY_PAID])), Decimal("0.00"))
        return Response(
            {
                "currency": "KES",
                "total_fines_count": qs.count(),
                "unpaid_fines_count": qs.filter(status__in=[Fine.Status.UNPAID, Fine.Status.PARTIALLY_PAID]).count(),
                "total_assessed": f"{total_assessed:.2f}",
                "total_paid": f"{total_paid:.2f}",
                "unpaid_balance": f"{unpaid_balance:.2f}",
            }
        )

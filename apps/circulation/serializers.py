"""DRF Serializers for Loans, Reservations, and Fines."""

from decimal import Decimal

from rest_framework import serializers

from apps.catalog.models import Book
from apps.members.models import Member

from .models import Fine, Loan, Reservation


class LoanSerializer(serializers.ModelSerializer):
    book_title = serializers.CharField(source="book.title", read_only=True)
    book_isbn = serializers.CharField(source="book.isbn", read_only=True)
    member_code = serializers.CharField(source="member.member_code", read_only=True)
    member_name = serializers.CharField(source="member.user.full_name", read_only=True)
    is_overdue = serializers.ReadOnlyField()
    overdue_days = serializers.ReadOnlyField()

    class Meta:
        model = Loan
        fields = [
            "id",
            "book",
            "book_title",
            "book_isbn",
            "member",
            "member_code",
            "member_name",
            "issued_by",
            "returned_to",
            "borrowed_at",
            "due_date",
            "returned_at",
            "renewal_count",
            "max_renewals",
            "status",
            "is_overdue",
            "overdue_days",
            "notes",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class LoanBorrowSerializer(serializers.Serializer):
    book_id = serializers.PrimaryKeyRelatedField(queryset=Book.objects.all())
    member_id = serializers.PrimaryKeyRelatedField(queryset=Member.objects.all(), required=False, allow_null=True)
    loan_days = serializers.IntegerField(min_value=1, max_value=180, required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class LoanReturnSerializer(serializers.Serializer):
    condition = serializers.ChoiceField(choices=["good", "damaged", "lost"], default="good")
    damage_fee = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, default=Decimal("0.00"))
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class LoanRenewSerializer(serializers.Serializer):
    extra_days = serializers.IntegerField(min_value=1, max_value=60, required=False, allow_null=True)


class ReservationSerializer(serializers.ModelSerializer):
    book_title = serializers.CharField(source="book.title", read_only=True)
    book_isbn = serializers.CharField(source="book.isbn", read_only=True)
    member_code = serializers.CharField(source="member.member_code", read_only=True)
    member_name = serializers.CharField(source="member.user.full_name", read_only=True)

    class Meta:
        model = Reservation
        fields = [
            "id",
            "book",
            "book_title",
            "book_isbn",
            "member",
            "member_code",
            "member_name",
            "queue_position",
            "status",
            "reserved_at",
            "notified_at",
            "expires_at",
            "notes",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class ReservationCreateSerializer(serializers.Serializer):
    book_id = serializers.PrimaryKeyRelatedField(queryset=Book.objects.all())
    member_id = serializers.PrimaryKeyRelatedField(queryset=Member.objects.all(), required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class FineSerializer(serializers.ModelSerializer):
    member_code = serializers.CharField(source="member.member_code", read_only=True)
    member_name = serializers.CharField(source="member.user.full_name", read_only=True)
    balance_due = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = Fine
        fields = [
            "id",
            "loan",
            "member",
            "member_code",
            "member_name",
            "amount",
            "paid_amount",
            "balance_due",
            "currency",
            "reason",
            "status",
            "assessed_at",
            "paid_at",
            "waived_by",
            "waiver_reason",
            "notes",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "paid_amount",
            "balance_due",
            "status",
            "assessed_at",
            "paid_at",
            "waived_by",
            "waiver_reason",
            "created_at",
            "updated_at",
        ]


class FinePaySerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0.01"))
    reference = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    notes = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


class FineWaiveSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")

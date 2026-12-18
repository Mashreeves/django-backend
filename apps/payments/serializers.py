"""DRF Serializers for M-Pesa STK Push and Transaction inspection."""

from decimal import Decimal

from rest_framework import serializers

from apps.circulation.models import Fine

from .models import MpesaTransaction


class MpesaTransactionSerializer(serializers.ModelSerializer):
    member_code = serializers.CharField(source="member.member_code", read_only=True)
    fine_status = serializers.CharField(source="fine.status", read_only=True)
    fine_balance_due = serializers.DecimalField(
        source="fine.balance_due", max_digits=10, decimal_places=2, read_only=True
    )

    class Meta:
        model = MpesaTransaction
        fields = [
            "id",
            "fine",
            "fine_status",
            "fine_balance_due",
            "member",
            "member_code",
            "phone_number",
            "amount",
            "currency",
            "account_reference",
            "transaction_desc",
            "merchant_request_id",
            "checkout_request_id",
            "mpesa_receipt_number",
            "result_code",
            "result_desc",
            "status",
            "reconciled",
            "completed_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class STKPushInitiateSerializer(serializers.Serializer):
    fine_id = serializers.PrimaryKeyRelatedField(queryset=Fine.objects.all())
    phone_number = serializers.CharField(max_length=25)
    amount = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("1.00"),
        required=False,
        allow_null=True,
    )


class MpesaCallbackWebhookSerializer(serializers.Serializer):
    Body = serializers.DictField()

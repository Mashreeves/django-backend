"""DRF Views for M-Pesa STK Push initiation, Daraja Webhook Callback & Transaction Tracking."""

import hmac

from django.conf import settings
from drf_spectacular.utils import OpenApiExample, extend_schema, extend_schema_view
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsOwnerOrStaff

from .client import DarajaClient
from .models import MpesaTransaction
from .serializers import (
    MpesaCallbackWebhookSerializer,
    MpesaTransactionSerializer,
    STKPushInitiateSerializer,
)
from .services import initiate_fine_stk_push, process_mpesa_callback


class STKPushInitiateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        tags=["Payments - M-Pesa"],
        summary="Initiate M-Pesa Daraja STK Push for a library fine",
        request=STKPushInitiateSerializer,
        responses={201: MpesaTransactionSerializer},
        examples=[
            OpenApiExample(
                "STK Push Fine Payment",
                value={
                    "fine_id": "00000000-0000-0000-0000-000000000000",
                    "phone_number": "0712345678",
                    "amount": "100.00",
                },
                request_only=True,
            )
        ],
    )
    def post(self, request):
        serializer = STKPushInitiateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        fine = serializer.validated_data["fine_id"]

        if not request.user.is_library_staff and fine.member.user_id != request.user.id:
            raise PermissionDenied("You may only initiate M-Pesa payments for your own fines.")

        tx = initiate_fine_stk_push(
            fine=fine,
            phone_number=serializer.validated_data["phone_number"],
            amount=serializer.validated_data.get("amount"),
            initiated_by=request.user,
        )
        return Response(MpesaTransactionSerializer(tx).data, status=status.HTTP_201_CREATED)


class MpesaCallbackWebhookView(APIView):
    """Receives asynchronous Safaricom Daraja STK Push callbacks and reconciles Fines."""

    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    @extend_schema(
        tags=["Payments - M-Pesa"],
        summary="Safaricom M-Pesa STK Push callback webhook",
        request=MpesaCallbackWebhookSerializer,
        responses={200: {"type": "object"}},
        examples=[
            OpenApiExample(
                "Daraja Success Callback",
                value={
                    "Body": {
                        "stkCallback": {
                            "MerchantRequestID": "MRQ-EXAMPLE123",
                            "CheckoutRequestID": "ws_CO_EXAMPLE123",
                            "ResultCode": 0,
                            "ResultDesc": "The service request is processed successfully.",
                            "CallbackMetadata": {
                                "Item": [
                                    {"Name": "Amount", "Value": 100.0},
                                    {"Name": "MpesaReceiptNumber", "Value": "SLK90MPESA1"},
                                    {"Name": "PhoneNumber", "Value": 254712345678},
                                ]
                            },
                        }
                    }
                },
                request_only=True,
            )
        ],
    )
    def post(self, request):
        expected_secret = settings.MPESA_CONFIG.get("WEBHOOK_SECRET")
        if expected_secret:
            provided = request.headers.get("X-Webhook-Secret", "")
            if not hmac.compare_digest(expected_secret, provided):
                raise PermissionDenied("Invalid webhook signature/secret.")

        result = process_mpesa_callback(request.data)
        tx = result["transaction"]
        return Response(
            {
                "ResultCode": 0,
                "ResultDesc": "Accepted",
                "transaction_id": str(tx.id),
                "checkout_request_id": tx.checkout_request_id,
                "status": tx.status,
                "reconciled": tx.reconciled,
                "reconciled_now": result["reconciled_now"],
            },
            status=status.HTTP_200_OK,
        )


@extend_schema_view(
    list=extend_schema(tags=["Payments - M-Pesa"], summary="List M-Pesa transactions"),
    retrieve=extend_schema(tags=["Payments - M-Pesa"], summary="Retrieve M-Pesa transaction details"),
)
class MpesaTransactionViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = MpesaTransaction.objects.select_related("fine", "member", "member__user").all()
    serializer_class = MpesaTransactionSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]
    filterset_fields = ["status", "reconciled", "fine", "member"]
    search_fields = ["checkout_request_id", "mpesa_receipt_number", "phone_number", "account_reference"]
    ordering_fields = ["created_at", "amount", "completed_at"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return MpesaTransaction.objects.none()
        qs = MpesaTransaction.objects.select_related("fine", "member", "member__user")
        if self.request.user.is_library_staff:
            return qs
        return qs.filter(member__user=self.request.user)

    @extend_schema(tags=["Payments - M-Pesa"], summary="Query STK Push transaction status from Daraja")
    @action(detail=True, methods=["post"])
    def query(self, request, pk=None):
        tx = self.get_object()
        client = DarajaClient()
        query_resp = client.query_stk_status(tx.checkout_request_id or "")
        return Response(
            {
                "transaction": MpesaTransactionSerializer(tx).data,
                "daraja_query": query_resp,
            }
        )

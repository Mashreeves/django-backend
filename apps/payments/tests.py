"""Tests for Architecture 5: M-Pesa STK Push, Idempotent Webhook & Fine Reconciliation."""

from decimal import Decimal

from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.circulation.models import Fine
from apps.members.services import register_member
from apps.payments.models import MpesaTransaction


class MpesaPaymentsTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.member = register_member(
            email="ishmael@kisii.ac.ke",
            first_name="Ishmael",
            last_name="Mogwasi",
            reg_no="IN13/00241/24",
            phone_number="0712345678",
        )

    def setUp(self):
        self.client = APIClient()
        self.fine = Fine.objects.create(
            member=self.member,
            amount=Decimal("100.00"),
            reason=Fine.Reason.OVERDUE,
            notes="5 days overdue",
        )

    def test_stk_push_initiation_and_idempotent_callback_reconciliation(self):
        self.client.force_authenticate(user=self.member.user)
        init_resp = self.client.post(
            "/api/v1/payments/mpesa/stk-push/",
            {"fine_id": str(self.fine.id), "phone_number": "0712345678"},
            format="json",
        )
        self.assertEqual(init_resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(init_resp.data["phone_number"], "254712345678")
        self.assertEqual(init_resp.data["status"], MpesaTransaction.Status.PENDING)
        checkout_id = init_resp.data["checkout_request_id"]
        merchant_id = init_resp.data["merchant_request_id"]
        tx_id = init_resp.data["id"]

        # Asynchronous Safaricom Daraja callback arrives (unauthenticated webhook)
        callback_payload = {
            "Body": {
                "stkCallback": {
                    "MerchantRequestID": merchant_id,
                    "CheckoutRequestID": checkout_id,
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
        }
        webhook_client = APIClient()
        cb_resp = webhook_client.post("/api/v1/payments/mpesa/callback/", callback_payload, format="json")
        self.assertEqual(cb_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(cb_resp.data["status"], MpesaTransaction.Status.COMPLETED)
        self.assertTrue(cb_resp.data["reconciled"])
        self.assertTrue(cb_resp.data["reconciled_now"])

        # Fine is automatically reconciled as PAID
        self.fine.refresh_from_db()
        self.assertEqual(self.fine.status, Fine.Status.PAID)
        self.assertEqual(self.fine.paid_amount, Decimal("100.00"))
        self.assertEqual(self.fine.balance_due, Decimal("0.00"))

        # Duplicate webhook retry is idempotent (does NOT error or double-credit)
        dup_resp = webhook_client.post("/api/v1/payments/mpesa/callback/", callback_payload, format="json")
        self.assertEqual(dup_resp.status_code, status.HTTP_200_OK)
        self.assertFalse(dup_resp.data["reconciled_now"])
        self.fine.refresh_from_db()
        self.assertEqual(self.fine.paid_amount, Decimal("100.00"))

        # Query transaction status endpoint
        query_resp = self.client.post(f"/api/v1/payments/mpesa/transactions/{tx_id}/query/")
        self.assertEqual(query_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(query_resp.data["transaction"]["mpesa_receipt_number"], "SLK90MPESA1")

    def test_cancelled_stk_callback_leaves_fine_unpaid(self):
        self.client.force_authenticate(user=self.member.user)
        init_resp = self.client.post(
            "/api/v1/payments/mpesa/stk-push/",
            {"fine_id": str(self.fine.id), "phone_number": "+254712345678"},
            format="json",
        )
        checkout_id = init_resp.data["checkout_request_id"]
        cb_resp = APIClient().post(
            "/api/v1/payments/mpesa/callback/",
            {
                "Body": {
                    "stkCallback": {
                        "MerchantRequestID": init_resp.data["merchant_request_id"],
                        "CheckoutRequestID": checkout_id,
                        "ResultCode": 1032,
                        "ResultDesc": "Request cancelled by user",
                    }
                }
            },
            format="json",
        )
        self.assertEqual(cb_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(cb_resp.data["status"], MpesaTransaction.Status.CANCELLED)
        self.fine.refresh_from_db()
        self.assertEqual(self.fine.status, Fine.Status.UNPAID)

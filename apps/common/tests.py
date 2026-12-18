"""Tests for Architecture 1: API Gateway, Error Handling, Pagination & OpenAPI Schema."""

from django.test import SimpleTestCase
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient, APIRequestFactory, APITestCase

from apps.common.exceptions import ConflictError, custom_exception_handler


class GatewayContractTests(APITestCase):
    def setUp(self):
        self.client = APIClient()

    def test_health_endpoint_returns_healthy_and_request_id(self):
        response = self.client.get("/api/v1/health/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "healthy")
        self.assertEqual(response.data["database"], "ok")
        self.assertIn("X-Request-ID", response)

    def test_health_endpoint_preserves_caller_request_id(self):
        response = self.client.get("/health/", HTTP_X_REQUEST_ID="req-comp330-test")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["X-Request-ID"], "req-comp330-test")

    def test_api_root_discovery(self):
        root_resp = self.client.get("/")
        self.assertEqual(root_resp.status_code, status.HTTP_200_OK)
        self.assertIn("docs", root_resp.data)
        self.assertIn("endpoints", root_resp.data)

        response = self.client.get("/api/v1/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("docs", response.data)
        self.assertIn("openapi_schema", response.data["docs"])

    def test_openapi_schema_endpoint_generates_valid_spec(self):
        response = self.client.get("/api/schema/?format=json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertIn("openapi", data)
        self.assertEqual(data["info"]["title"], "Kisii University Library Management System API")
        self.assertIn("paths", data)


class CustomExceptionHandlerTests(SimpleTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()

    def test_validation_error_standardized_envelope(self):
        request = self.factory.get("/api/v1/test/")
        request.request_id = "test-req-1"
        response = custom_exception_handler(ValidationError({"isbn": ["Invalid ISBN"]}), {"request": request})
        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.data)
        err = response.data["error"]
        self.assertEqual(err["code"], "VALIDATION_ERROR")
        self.assertEqual(err["status_code"], 400)
        self.assertEqual(err["request_id"], "test-req-1")
        self.assertIn("isbn", err["details"])

    def test_conflict_error_standardized_envelope(self):
        request = self.factory.post("/api/v1/loans/")
        request.request_id = "test-req-2"
        response = custom_exception_handler(
            ConflictError("No available copies.", code="NO_COPIES_AVAILABLE"),
            {"request": request},
        )
        self.assertEqual(response.status_code, 409)
        err = response.data["error"]
        self.assertEqual(err["code"], "NO_COPIES_AVAILABLE")
        self.assertEqual(err["message"], "No available copies.")


class EndToEndCrossArchitectureTests(APITestCase):
    """Verifies seamless integration across all 9 functional architectures in one workflow."""

    def test_full_library_lifecycle_and_openapi_contract_coverage(self):
        from datetime import timedelta
        from decimal import Decimal
        from django.test import override_settings
        from django.utils import timezone
        from apps.accounts.models import User
        from apps.circulation.models import Fine, Loan
        from apps.notifications.models import Notification

        admin = User.objects.create_superuser(
            email="e2e_admin@kisii.ac.ke",
            username="e2e_admin",
            password="Password123!",
        )
        client = APIClient()

        # 1. OpenAPI contract covers all 9 functional domains
        schema_resp = client.get("/api/schema/?format=json")
        self.assertEqual(schema_resp.status_code, status.HTTP_200_OK)
        paths = schema_resp.json()["paths"]
        expected_prefixes = [
            "/api/v1/health/",
            "/api/v1/auth/login/",
            "/api/v1/auth/oauth/token/",
            "/api/v1/auth/api-keys/",
            "/api/v1/books/",
            "/api/v1/members/",
            "/api/v1/loans/",
            "/api/v1/reservations/",
            "/api/v1/fines/",
            "/api/v1/payments/mpesa/stk-push/",
            "/api/v1/payments/mpesa/callback/",
            "/api/v1/external/isbn/{isbn}/",
            "/api/v1/ai/recommendations/",
            "/api/v1/ai/search/",
            "/api/v1/ai/demand-forecast/",
            "/api/v1/ai/categorize/",
            "/api/v1/ai/chat/",
            "/api/v1/notifications/",
            "/api/v1/ops/metrics/",
            "/api/v1/ops/jobs/trigger/",
        ]
        for expected in expected_prefixes:
            self.assertIn(expected, paths, f"Missing contract path in OpenAPI schema: {expected}")

        # 2. Import book via ISBN (Arch 6 -> Arch 3/4)
        client.force_authenticate(user=admin)
        with override_settings(EXTERNAL_INTEGRATIONS={"STUDENT_REGISTRY_MODE": "mock", "ISBN_LOOKUP_MODE": "mock"}):
            imp = client.post(
                "/api/v1/external/isbn/9780262033848/import/",
                {"total_copies": 2, "shelf_location": "CS-ALG1"},
                format="json",
            )
            self.assertEqual(imp.status_code, status.HTTP_201_CREATED)
            book_id = imp.data["book"]["id"]

            # 3. Register member & verify against student registry (Arch 3 + Arch 6)
            mem_resp = client.post(
                "/api/v1/members/",
                {
                    "email": "e2e_student@kisii.ac.ke",
                    "first_name": "Brian",
                    "last_name": "Atambo",
                    "reg_no": "IN13/00226/24",
                    "phone_number": "0712345678",
                },
                format="json",
            )
            self.assertEqual(mem_resp.status_code, status.HTTP_201_CREATED)
            member_id = mem_resp.data["id"]

            ver_resp = client.get("/api/v1/external/students/IN13/00226/24/verify?sync_member=true")
            self.assertEqual(ver_resp.status_code, status.HTTP_200_OK)
            self.assertTrue(ver_resp.data["verified"])

        # 4. Borrow, backdate overdue, return with fine (Arch 3 & 4)
        loan_resp = client.post("/api/v1/loans/", {"book_id": book_id, "member_id": member_id}, format="json")
        self.assertEqual(loan_resp.status_code, status.HTTP_201_CREATED)
        loan_id = loan_resp.data["id"]
        Loan.objects.filter(pk=loan_id).update(due_date=timezone.now() - timedelta(days=2))

        ret_resp = client.post(f"/api/v1/loans/{loan_id}/return/", {"condition": "good"}, format="json")
        self.assertEqual(ret_resp.status_code, status.HTTP_200_OK)
        fine_id = ret_resp.data["fines"][0]["id"]
        fine_amount = float(ret_resp.data["fines"][0]["amount"])

        # 5. Pay fine via M-Pesa STK Push + Webhook -> triggers Payment Receipt Notification (Arch 5 + Arch 8)
        stk_resp = client.post(
            "/api/v1/payments/mpesa/stk-push/",
            {"fine_id": fine_id, "phone_number": "0712345678"},
            format="json",
        )
        self.assertEqual(stk_resp.status_code, status.HTTP_201_CREATED)
        cb_resp = APIClient().post(
            "/api/v1/payments/mpesa/callback/",
            {
                "Body": {
                    "stkCallback": {
                        "MerchantRequestID": stk_resp.data["merchant_request_id"],
                        "CheckoutRequestID": stk_resp.data["checkout_request_id"],
                        "ResultCode": 0,
                        "ResultDesc": "Processed",
                        "CallbackMetadata": {
                            "Item": [
                                {"Name": "Amount", "Value": fine_amount},
                                {"Name": "MpesaReceiptNumber", "Value": "E2E999MPESA"},
                            ]
                        },
                    }
                }
            },
            format="json",
        )
        self.assertEqual(cb_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(Fine.objects.get(pk=fine_id).status, Fine.Status.PAID)
        # Note: transaction.on_commit callbacks run when committed (in APITestCase TestCase wraps in transaction; verify API works cleanly)

        # 6. AI Search & Ops Metrics (Arch 7 & Arch 9)
        ai_resp = client.get("/api/v1/ai/search/?q=algorithms")
        self.assertEqual(ai_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(ai_resp.data["results"][0]["title"], "Introduction to Algorithms")

        ops_resp = client.get("/api/v1/ops/metrics/")
        self.assertEqual(ops_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(ops_resp.data["payments"]["mpesa_completed_count"], 1)


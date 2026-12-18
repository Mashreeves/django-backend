"""Tests for Architecture 6: Configurable Student Registry & External ISBN Lookup."""

from django.test import override_settings
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.catalog.models import Book
from apps.integrations.models import MockStudentRecord
from apps.members.services import register_member


class ExternalIntegrationsTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.librarian = User.objects.create_user(
            email="ocholla@kisii.ac.ke",
            username="ocholla",
            password="Password123!",
            role=User.Role.LIBRARIAN,
        )
        cls.member = register_member(
            email="brian.atambo@kisiiuniversity.ac.ke",
            first_name="Brian",
            last_name="Atambo",
            reg_no="IN13/00226/24",
        )

    def setUp(self):
        self.client = APIClient()

    def test_verify_student_fixture_with_slashes_and_member_sync(self):
        self.client.force_authenticate(user=self.librarian)
        # Verify via API v1 path (with slash-containing regNo!)
        resp = self.client.get("/api/v1/external/students/IN13/00226/24/verify?sync_member=true")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertTrue(resp.data["verified"])
        self.assertEqual(resp.data["full_name"], "Brian Atambo")

        self.member.refresh_from_db()
        self.assertTrue(self.member.verified_with_registry)

        # Verify via root contract alias `/external/students/{regNo}/verify`
        root_resp = self.client.get("/external/students/IN13/00140/24/verify")
        self.assertEqual(root_resp.status_code, status.HTTP_200_OK)
        self.assertTrue(root_resp.data["verified"])

        # Graduated student returns verified=False
        grad_resp = self.client.get("/api/v1/external/students/IN13/00000/19/verify")
        self.assertEqual(grad_resp.status_code, status.HTTP_200_OK)
        self.assertFalse(grad_resp.data["verified"])

        # Unknown student returns 404
        miss_resp = self.client.get("/api/v1/external/students/IN99/99999/99/verify")
        self.assertEqual(miss_resp.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(miss_resp.data["error"]["code"], "STUDENT_NOT_FOUND")

    def test_configurable_db_mock_student_overrides_fixture(self):
        self.client.force_authenticate(user=self.librarian)
        create_resp = self.client.post(
            "/api/v1/external/mock-students/",
            {
                "reg_no": "IN13/00777/24",
                "full_name": "Custom Configured Student",
                "program": "BSc. Software Engineering",
                "year_of_study": 2,
                "enrollment_status": MockStudentRecord.EnrollmentStatus.ACTIVE,
                "is_eligible": True,
            },
            format="json",
        )
        self.assertEqual(create_resp.status_code, status.HTTP_201_CREATED)

        verify_resp = self.client.get("/api/v1/external/students/IN13/00777/24/verify")
        self.assertEqual(verify_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(verify_resp.data["source"], "mock_registry_db")
        self.assertTrue(verify_resp.data["verified"])

    @override_settings(EXTERNAL_INTEGRATIONS={"STUDENT_REGISTRY_MODE": "mock", "ISBN_LOOKUP_MODE": "mock"})
    def test_isbn_lookup_cache_and_catalog_import(self):
        self.client.force_authenticate(user=self.librarian)
        resp = self.client.get("/api/v1/external/isbn/978-0-13-235088-4/")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["title"], "Clean Code")
        self.assertFalse(resp.data["from_cache"])

        # Second call hits local cache
        resp2 = self.client.get("/api/v1/external/isbn/9780132350884/")
        self.assertEqual(resp2.status_code, status.HTTP_200_OK)
        self.assertTrue(resp2.data["from_cache"])

        # Import directly into catalog
        imp_resp = self.client.post(
            "/api/v1/external/isbn/9780132350884/import/",
            {"total_copies": 3, "shelf_location": "CS-B04"},
            format="json",
        )
        self.assertEqual(imp_resp.status_code, status.HTTP_201_CREATED)
        self.assertTrue(imp_resp.data["created"])
        self.assertTrue(Book.objects.filter(isbn="9780132350884", total_copies=3).exists())

"""Tests for Member registration, RBAC isolation, suspension, activation & eligibility."""

from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.members.models import Member


class MemberLifecycleTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.librarian = User.objects.create_user(
            email="lib_mem@kisii.ac.ke",
            username="lib_mem",
            password="Password123!",
            role=User.Role.LIBRARIAN,
        )
        cls.student_user = User.objects.create_user(
            email="marion@kisii.ac.ke",
            username="marion",
            first_name="Oluoch",
            last_name="Marion",
            reg_no="IN13/00232/24",
            password="Password123!",
            role=User.Role.MEMBER,
        )

    def setUp(self):
        self.client = APIClient()

    def test_staff_and_self_member_lifecycle(self):
        # Student self-registers their member profile
        self.client.force_authenticate(user=self.student_user)
        resp = self.client.post(
            "/api/v1/members/",
            {"member_type": "student", "faculty": "SIST", "department": "Computer Science"},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        member_id = resp.data["id"]
        self.assertTrue(resp.data["member_code"].startswith("KUL-"))
        self.assertEqual(resp.data["max_borrow_limit"], 5)

        # /members/me/ works
        me_resp = self.client.get("/api/v1/members/me/")
        self.assertEqual(me_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(me_resp.data["id"], member_id)

        # Student cannot suspend themselves
        deny_resp = self.client.post(f"/api/v1/members/{member_id}/suspend/", {"reason": "Test"}, format="json")
        self.assertEqual(deny_resp.status_code, status.HTTP_403_FORBIDDEN)

        # Librarian registers a faculty member
        self.client.force_authenticate(user=self.librarian)
        fac_resp = self.client.post(
            "/api/v1/members/",
            {
                "email": "dr.otieno@kisii.ac.ke",
                "first_name": "Prof",
                "last_name": "Otieno",
                "member_type": "faculty",
                "faculty": "SIST",
            },
            format="json",
        )
        self.assertEqual(fac_resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(fac_resp.data["max_borrow_limit"], 10)
        self.assertEqual(fac_resp.data["loan_period_days"], 28)

        # Librarian suspends student -> eligibility becomes False
        susp_resp = self.client.post(
            f"/api/v1/members/{member_id}/suspend/",
            {"reason": "Unreturned reference material"},
            format="json",
        )
        self.assertEqual(susp_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(susp_resp.data["status"], Member.Status.SUSPENDED)

        elig_resp = self.client.get(f"/api/v1/members/{member_id}/eligibility/")
        self.assertEqual(elig_resp.status_code, status.HTTP_200_OK)
        self.assertFalse(elig_resp.data["eligible"])

        # Librarian reactivates student -> eligibility restored
        act_resp = self.client.post(f"/api/v1/members/{member_id}/activate/", {"extend_days": 365}, format="json")
        self.assertEqual(act_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(act_resp.data["status"], Member.Status.ACTIVE)

        elig_resp2 = self.client.get(f"/api/v1/members/{member_id}/eligibility/")
        self.assertTrue(elig_resp2.data["eligible"])

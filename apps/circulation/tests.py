"""Tests for Circulation: Borrow, Return, Renew, Waitlist Queue Promotion, Overdue & Fines."""

from datetime import timedelta
from decimal import Decimal

from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.catalog.models import Book, Category
from apps.circulation.models import Fine, Loan, Reservation
from apps.members.services import register_member


class CirculationDomainTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.librarian = User.objects.create_user(
            email="lib_circ@kisii.ac.ke",
            username="lib_circ",
            password="Password123!",
            role=User.Role.LIBRARIAN,
        )
        cls.member_a = register_member(
            email="danis@kisii.ac.ke",
            first_name="Danis",
            last_name="Malon",
            reg_no="IN13/00010/21",
        )
        cls.member_b = register_member(
            email="alphonce@kisii.ac.ke",
            first_name="Alphonce",
            last_name="Ouma",
            reg_no="IN13/00236/24",
        )
        cls.category = Category.objects.create(name="Software Engineering", dewey_code="005.1")

    def setUp(self):
        self.client = APIClient()
        self.book = Book.objects.create(
            isbn="9780132350884",
            title="Clean Code",
            category=self.category,
            total_copies=1,
            available_copies=1,
        )

    def test_borrow_renew_waitlist_promotion_and_overdue_fine(self):
        # Member A borrows the sole copy
        self.client.force_authenticate(user=self.member_a.user)
        borrow_resp = self.client.post("/api/v1/loans/", {"book_id": str(self.book.id)}, format="json")
        self.assertEqual(borrow_resp.status_code, status.HTTP_201_CREATED)
        loan_id = borrow_resp.data["id"]

        self.book.refresh_from_db()
        self.assertEqual(self.book.available_copies, 0)
        self.assertEqual(self.book.status, Book.Status.CHECKED_OUT)

        # Member A renews once successfully
        renew_resp = self.client.post(f"/api/v1/loans/{loan_id}/renew/", {"extra_days": 7}, format="json")
        self.assertEqual(renew_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(renew_resp.data["renewal_count"], 1)

        # Member B tries to borrow -> 409 NO_COPIES_AVAILABLE
        self.client.force_authenticate(user=self.member_b.user)
        fail_borrow = self.client.post("/api/v1/loans/", {"book_id": str(self.book.id)}, format="json")
        self.assertEqual(fail_borrow.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(fail_borrow.data["error"]["code"], "NO_COPIES_AVAILABLE")

        # Member B places a reservation -> queued as PENDING #1
        res_resp = self.client.post("/api/v1/reservations/", {"book_id": str(self.book.id)}, format="json")
        self.assertEqual(res_resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res_resp.data["status"], Reservation.Status.PENDING)
        self.assertEqual(res_resp.data["queue_position"], 1)
        res_id = res_resp.data["id"]

        # Member A now cannot renew because waitlist exists!
        self.client.force_authenticate(user=self.member_a.user)
        blocked_renew = self.client.post(f"/api/v1/loans/{loan_id}/renew/", format="json")
        self.assertEqual(blocked_renew.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(blocked_renew.data["error"]["code"], "RESERVATION_WAITLIST_CONFLICT")

        # Backdate due_date by 3 days to verify overdue fine calculation on return
        Loan.objects.filter(pk=loan_id).update(due_date=timezone.now() - timedelta(days=3, hours=1))

        # Librarian processes return -> overdue fine assessed + Member B reservation promoted to READY
        self.client.force_authenticate(user=self.librarian)
        ret_resp = self.client.post(f"/api/v1/loans/{loan_id}/return/", {"condition": "good"}, format="json")
        self.assertEqual(ret_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(ret_resp.data["loan"]["status"], Loan.Status.RETURNED)
        self.assertEqual(len(ret_resp.data["fines"]), 1)
        fine_data = ret_resp.data["fines"][0]
        self.assertEqual(Decimal(fine_data["amount"]), Decimal("80.00"))  # 4 ceil days * KES 20
        self.assertIsNotNone(ret_resp.data["promoted_reservation"])
        self.assertEqual(ret_resp.data["promoted_reservation"]["status"], Reservation.Status.READY)

        # Book copy stays held (available_copies == 0) until Member B fulfills or cancels
        self.book.refresh_from_db()
        self.assertEqual(self.book.available_copies, 0)

        # Librarian fulfills Member B's READY reservation -> becomes active Loan
        fulfill_resp = self.client.post(f"/api/v1/reservations/{res_id}/fulfill/")
        self.assertEqual(fulfill_resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(fulfill_resp.data["member"], self.member_b.id)

        # Pay fine partially then fully
        fine_id = fine_data["id"]
        part_resp = self.client.post(f"/api/v1/fines/{fine_id}/pay/", {"amount": "30.00", "reference": "CASH-01"}, format="json")
        self.assertEqual(part_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(part_resp.data["status"], Fine.Status.PARTIALLY_PAID)
        self.assertEqual(part_resp.data["balance_due"], "50.00")

        full_resp = self.client.post(f"/api/v1/fines/{fine_id}/pay/", {"amount": "50.00", "reference": "CASH-02"}, format="json")
        self.assertEqual(full_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(full_resp.data["status"], Fine.Status.PAID)
        self.assertEqual(full_resp.data["balance_due"], "0.00")

    def test_cancel_ready_reservation_releases_copy(self):
        self.client.force_authenticate(user=self.member_a.user)
        res_resp = self.client.post("/api/v1/reservations/", {"book_id": str(self.book.id)}, format="json")
        self.assertEqual(res_resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res_resp.data["status"], Reservation.Status.READY)
        self.book.refresh_from_db()
        self.assertEqual(self.book.available_copies, 0)

        cancel_resp = self.client.post(f"/api/v1/reservations/{res_resp.data['id']}/cancel/")
        self.assertEqual(cancel_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(cancel_resp.data["status"], Reservation.Status.CANCELLED)
        self.book.refresh_from_db()
        self.assertEqual(self.book.available_copies, 1)

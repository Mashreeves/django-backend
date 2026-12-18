"""Tests for Architecture 9: Scheduled Jobs, Observability Metrics, Cron Command & Seed Command."""

from datetime import timedelta

from django.core.management import call_command
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.catalog.models import Book, Category
from apps.circulation.models import Fine, Loan, Reservation
from apps.circulation.services import borrow_book, create_reservation
from apps.jobs.models import JobExecutionLog
from apps.members.services import register_member
from apps.notifications.models import Notification


class BackgroundJobsAndObservabilityTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser(
            email="ops_admin@kisii.ac.ke",
            username="ops_admin",
            password="Password123!",
        )
        cls.member_overdue = register_member(
            email="overdue_user@kisii.ac.ke",
            first_name="Overdue",
            last_name="Reader",
            phone_number="254712111222",
        )
        cls.member_due_soon = register_member(
            email="duesoon_user@kisii.ac.ke",
            first_name="Soon",
            last_name="Reader",
            phone_number="254712333444",
        )
        cls.cat = Category.objects.create(name="Operating Systems")
        cls.book1 = Book.objects.create(isbn="9781118063330", title="Operating System Concepts", category=cls.cat, total_copies=3, available_copies=3)
        cls.book2 = Book.objects.create(isbn="9780134092669", title="Modern Operating Systems", category=cls.cat, total_copies=1, available_copies=1)

    def setUp(self):
        self.client = APIClient()

    def test_scheduled_jobs_overdue_reminders_and_reservation_expiry(self):
        # Create an overdue loan
        overdue_loan = borrow_book(book_id=self.book1.id, member=self.member_overdue)
        Loan.objects.filter(pk=overdue_loan.pk).update(due_date=timezone.now() - timedelta(days=2))

        # Create a due-soon loan (due in 24 hours)
        due_soon_loan = borrow_book(book_id=self.book1.id, member=self.member_due_soon)
        Loan.objects.filter(pk=due_soon_loan.pk).update(due_date=timezone.now() + timedelta(hours=24))

        # Create an expired READY reservation
        ready_res = create_reservation(book_id=self.book2.id, member=self.member_due_soon)
        Reservation.objects.filter(pk=ready_res.pk).update(expires_at=timezone.now() - timedelta(hours=1))

        # Admin triggers all jobs via API
        self.client.force_authenticate(user=self.admin)
        trig_resp = self.client.post("/api/v1/ops/jobs/trigger/", {"job": "all"}, format="json")
        self.assertEqual(trig_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(trig_resp.data["results"]["overdue"]["summary"]["newly_marked_overdue"], 1)
        self.assertGreaterEqual(trig_resp.data["results"]["overdue"]["summary"]["alerts_sent"], 1)
        self.assertGreaterEqual(trig_resp.data["results"]["reminders"]["summary"]["reminders_sent"], 1)
        self.assertEqual(trig_resp.data["results"]["reservations"]["summary"]["expired_reservations"], 1)

        # Verify DB state updated properly
        overdue_loan.refresh_from_db()
        self.assertEqual(overdue_loan.status, Loan.Status.OVERDUE)
        self.assertTrue(Fine.objects.filter(loan=overdue_loan, reason=Fine.Reason.OVERDUE).exists())

        ready_res.refresh_from_db()
        self.assertEqual(ready_res.status, Reservation.Status.EXPIRED)
        self.book2.refresh_from_db()
        self.assertEqual(self.book2.available_copies, 1)

        # Verify JobExecutionLog & Metrics endpoints
        self.assertGreaterEqual(JobExecutionLog.objects.count(), 4)
        metrics_resp = self.client.get("/api/v1/ops/metrics/")
        self.assertEqual(metrics_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(metrics_resp.data["circulation"]["overdue_loans"], 1)
        self.assertGreaterEqual(Notification.objects.count(), 2)

        logs_resp = self.client.get("/api/v1/ops/jobs/logs/")
        self.assertEqual(logs_resp.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(logs_resp.data["count"], 4)

    def test_management_commands_seed_and_run_scheduled_jobs(self):
        call_command("seed_library")
        self.assertGreaterEqual(Book.objects.count(), 5)
        for email, pwd in [
            ("admin@kisiiuniversity.ac.ke", "Admin@12345"),
            ("librarian@kisiiuniversity.ac.ke", "Librarian@12345"),
            ("brian.atambo@kisiiuniversity.ac.ke", "Student@12345"),
        ]:
            resp = self.client.post("/api/v1/auth/login/", {"email": email, "password": pwd}, format="json")
            self.assertEqual(resp.status_code, status.HTTP_200_OK, f"Seeded login failed for {email}")
        call_command("run_scheduled_jobs", "--job", "all")
        self.assertTrue(JobExecutionLog.objects.filter(trigger_source=JobExecutionLog.TriggerSource.CLI).exists())

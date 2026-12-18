"""Tests for Architecture 8: Email & SMS Dispatch, Delivery Logs, Read & Retry."""

from django.core import mail
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.members.services import register_member
from apps.notifications.models import Notification


class NotificationsTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.librarian = User.objects.create_user(
            email="gideon@kisii.ac.ke",
            username="gideon",
            password="Password123!",
            role=User.Role.LIBRARIAN,
        )
        cls.member = register_member(
            email="student_notif@kisii.ac.ke",
            first_name="Student",
            last_name="Notif",
            phone_number="254712000111",
        )

    def setUp(self):
        self.client = APIClient()

    def test_send_email_and_sms_notifications_and_delivery_logs(self):
        self.client.force_authenticate(user=self.librarian)

        # Send email notification
        email_resp = self.client.post(
            "/api/v1/notifications/send/",
            {
                "channel": "email",
                "notification_type": "due_reminder",
                "recipient_member_id": str(self.member.id),
                "subject": "Book Due Tomorrow",
                "message": "Your borrowed book is due tomorrow.",
            },
            format="json",
        )
        self.assertEqual(email_resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(email_resp.data["status"], Notification.Status.SENT)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].subject, "Book Due Tomorrow")
        notif_id = email_resp.data["id"]

        # Send SMS notification
        sms_resp = self.client.post(
            "/api/v1/notifications/send/",
            {
                "channel": "sms",
                "notification_type": "pickup_notice",
                "recipient_member_id": str(self.member.id),
                "message": "Your reserved book is ready for pickup.",
            },
            format="json",
        )
        self.assertEqual(sms_resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(sms_resp.data["status"], Notification.Status.SENT)
        self.assertEqual(sms_resp.data["provider"], "sms_mock")

        # Member views own notifications and marks one as read
        self.client.force_authenticate(user=self.member.user)
        list_resp = self.client.get("/api/v1/notifications/")
        self.assertEqual(list_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(list_resp.data["count"], 2)

        read_resp = self.client.post(f"/api/v1/notifications/{notif_id}/mark-read/")
        self.assertEqual(read_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(read_resp.data["status"], Notification.Status.READ)

        # Stats endpoint
        stats_resp = self.client.get("/api/v1/notifications/stats/")
        self.assertEqual(stats_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(stats_resp.data["total"], 2)

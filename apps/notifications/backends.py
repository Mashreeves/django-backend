"""Email (django.core.mail) and SMS Gateway dispatchers."""

import uuid

import requests
from django.conf import settings
from django.core.mail import send_mail


class EmailDispatcher:
    """Delivers email via Django's configured EMAIL_BACKEND."""

    def send(self, *, to_email: str, subject: str, message: str) -> dict:
        if not to_email:
            raise ValueError("Recipient email address is required.")
        sent_count = send_mail(
            subject=subject or "Kisii University Library Notification",
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[to_email],
            fail_silently=False,
        )
        return {
            "provider": "django.core.mail",
            "sent_count": sent_count,
            "recipient": to_email,
        }


class SMSDispatcher:
    """Delivers SMS via configurable gateway: mock, Africa's Talking, or generic HTTP webhook."""

    def __init__(self, config: dict | None = None):
        self.config = config or settings.SMS_GATEWAY
        self.provider = self.config.get("PROVIDER", "mock").lower()

    def send(self, *, phone_number: str, message: str) -> dict:
        if not phone_number:
            raise ValueError("Recipient phone number is required for SMS.")

        if self.provider == "mock":
            return {
                "provider": "sms_mock",
                "message_id": f"SMS-{uuid.uuid4().hex[:12].upper()}",
                "sender_id": self.config.get("SENDER_ID", "KISII_LIB"),
                "recipient": phone_number,
                "status": "Success",
            }

        if self.provider == "africastalking":
            url = "https://api.africastalking.com/version1/messaging"
            if self.config.get("USERNAME", "sandbox") == "sandbox":
                url = "https://api.sandbox.africastalking.com/version1/messaging"
            resp = requests.post(
                url,
                headers={
                    "apiKey": self.config.get("API_KEY", ""),
                    "Accept": "application/json",
                },
                data={
                    "username": self.config.get("USERNAME", "sandbox"),
                    "to": phone_number,
                    "message": message,
                    "from": self.config.get("SENDER_ID", "KISII_LIB"),
                },
                timeout=10,
            )
            resp.raise_for_status()
            return {"provider": "africastalking", "response": resp.json()}

        webhook_url = self.config.get("WEBHOOK_URL")
        if not webhook_url:
            raise ValueError("SMS_WEBHOOK_URL must be configured when SMS_PROVIDER=webhook.")
        resp = requests.post(
            webhook_url,
            json={
                "to": phone_number,
                "message": message,
                "sender_id": self.config.get("SENDER_ID", "KISII_LIB"),
            },
            timeout=10,
        )
        resp.raise_for_status()
        return {"provider": "sms_webhook", "status_code": resp.status_code}

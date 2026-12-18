"""Safaricom M-Pesa Daraja API client with configurable mock/sandbox/production modes."""

import base64
import re
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import requests
from django.conf import settings

from apps.common.exceptions import BusinessRuleError, ExternalServiceError


def normalize_kenyan_phone(raw_phone: str) -> str:
    """Normalizes Kenyan phone numbers (07..., 01..., +254...) to 254XXXXXXXXX format."""
    cleaned = re.sub(r"[\s\-\(\)\+]", "", raw_phone.strip())
    if cleaned.startswith("0") and len(cleaned) == 10 and cleaned[1] in ("7", "1"):
        cleaned = "254" + cleaned[1:]
    if not re.fullmatch(r"254[71]\d{8}", cleaned):
        raise BusinessRuleError(
            "Invalid Kenyan M-Pesa phone number. Use format 2547XXXXXXXX, 2541XXXXXXXX, or 07XXXXXXXX.",
            code="INVALID_PHONE_NUMBER",
        )
    return cleaned


class DarajaClient:
    """Client for Safaricom Daraja M-Pesa STK Push (Lipa Na M-Pesa Online)."""

    def __init__(self, config: dict | None = None):
        self.config = config or settings.MPESA_CONFIG
        self.mode = self.config.get("MODE", "mock").lower()
        self.base_url = self.config.get("BASE_URL", "https://sandbox.safaricom.co.ke").rstrip("/")
        self.shortcode = str(self.config.get("SHORTCODE", "174379"))
        self.passkey = self.config.get("PASSKEY", "")
        self.callback_url = self.config.get("CALLBACK_URL", "")
        self.timeout = int(self.config.get("TIMEOUT_SECONDS", 15))

    def _build_password(self, timestamp: str) -> str:
        raw = f"{self.shortcode}{self.passkey}{timestamp}".encode("utf-8")
        return base64.b64encode(raw).decode("utf-8")

    def get_access_token(self) -> str:
        if self.mode == "mock":
            return f"mock_daraja_token_{uuid.uuid4().hex[:12]}"

        consumer_key = self.config.get("CONSUMER_KEY")
        consumer_secret = self.config.get("CONSUMER_SECRET")
        if not consumer_key or not consumer_secret:
            raise ExternalServiceError("M-Pesa consumer credentials are not configured.", code="MPESA_CONFIG_ERROR")

        url = f"{self.base_url}/oauth/v1/generate?grant_type=client_credentials"
        try:
            resp = requests.get(url, auth=(consumer_key, consumer_secret), timeout=self.timeout)
            resp.raise_for_status()
            return resp.json()["access_token"]
        except Exception as exc:
            raise ExternalServiceError(f"Failed to obtain M-Pesa OAuth token: {exc}", code="MPESA_AUTH_FAILED") from exc

    def initiate_stk_push(
        self,
        *,
        phone_number: str,
        amount: Decimal,
        account_reference: str,
        transaction_desc: str,
    ) -> dict:
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        int_amount = max(1, int(amount.quantize(Decimal("1"))))
        payload = {
            "BusinessShortCode": self.shortcode,
            "Password": self._build_password(timestamp),
            "Timestamp": timestamp,
            "TransactionType": "CustomerPayBillOnline",
            "Amount": int_amount,
            "PartyA": phone_number,
            "PartyB": self.shortcode,
            "PhoneNumber": phone_number,
            "CallBackURL": self.callback_url,
            "AccountReference": account_reference[:12],
            "TransactionDesc": transaction_desc[:60] or "Library Fine Payment",
        }

        if self.mode == "mock":
            merchant_id = f"MRQ-{uuid.uuid4().hex[:12].upper()}"
            checkout_id = f"ws_CO_{timestamp}_{uuid.uuid4().hex[:10]}"
            return {
                "request_payload": {k: v for k, v in payload.items() if k != "Password"},
                "response": {
                    "MerchantRequestID": merchant_id,
                    "CheckoutRequestID": checkout_id,
                    "ResponseCode": "0",
                    "ResponseDescription": "Success. Request accepted for processing",
                    "CustomerMessage": "Success. Request accepted for processing",
                },
            }

        token = self.get_access_token()
        url = f"{self.base_url}/mpesa/stkpush/v1/processrequest"
        try:
            resp = requests.post(
                url,
                json=payload,
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            return {
                "request_payload": {k: v for k, v in payload.items() if k != "Password"},
                "response": resp.json(),
            }
        except Exception as exc:
            raise ExternalServiceError(f"M-Pesa STK Push initiation failed: {exc}", code="MPESA_STK_FAILED") from exc

    def query_stk_status(self, checkout_request_id: str) -> dict:
        if self.mode == "mock":
            return {
                "ResponseCode": "0",
                "ResponseDescription": "The service request has been accepted successfully",
                "CheckoutRequestID": checkout_request_id,
                "ResultCode": "0",
                "ResultDesc": "Mock query: transaction status available in local records.",
            }

        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        token = self.get_access_token()
        payload = {
            "BusinessShortCode": self.shortcode,
            "Password": self._build_password(timestamp),
            "Timestamp": timestamp,
            "CheckoutRequestID": checkout_request_id,
        }
        url = f"{self.base_url}/mpesa/stkpushquery/v1/query"
        try:
            resp = requests.post(
                url,
                json=payload,
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            return resp.json()
        except Exception as exc:
            raise ExternalServiceError(f"M-Pesa STK query failed: {exc}", code="MPESA_QUERY_FAILED") from exc

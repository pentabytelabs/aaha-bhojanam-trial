import os
import hmac
import hashlib
import json
import secrets
from datetime import timedelta
from fastapi import HTTPException
from core import APP_ENV, iso, now


class SandboxUPIProvider:
    """Non-production UPI simulator. Payments only succeed via a signed webhook, never via client return."""
    name = "sandbox"
    is_sandbox = True

    def __init__(self):
        self.secret = os.environ["SANDBOX_WEBHOOK_SECRET"]

    def create_intent(self, payment, restaurant):
        ref = "SBX" + secrets.token_hex(8).upper()
        amount = f"{payment['amount'] / 100:.2f}"
        vpa = restaurant.get("upi_vpa") or "sandbox@upi"
        uri = f"upi://pay?pa={vpa}&pn={restaurant['name'].replace(' ', '%20')}&am={amount}&tr={ref}&cu=INR"
        return {"provider_ref": ref, "upi_uri": uri, "expires_at": iso(now() + timedelta(minutes=10))}

    def sign(self, raw: bytes):
        return hmac.new(self.secret.encode(), raw, hashlib.sha256).hexdigest()

    def verify_webhook(self, raw: bytes, signature: str):
        if not signature or not hmac.compare_digest(self.sign(raw), signature):
            raise HTTPException(401, "Invalid webhook signature")
        return json.loads(raw)


def get_payment_provider():
    name = os.environ.get("PAYMENT_PROVIDER", "")
    if name == "sandbox" and APP_ENV != "production":
        return SandboxUPIProvider()
    raise HTTPException(503, "UPI payment provider is not configured for this restaurant")


class DevSmsProvider:
    """Development only: returns the OTP in the API response instead of sending SMS."""
    name = "dev"

    def send_otp(self, phone, code):
        return {"dev_otp": code}


def get_sms_provider():
    if os.environ.get("SMS_PROVIDER") == "dev" and APP_ENV == "development":
        return DevSmsProvider()
    raise HTTPException(503, "SMS provider is not configured. Please ask staff for assistance.")

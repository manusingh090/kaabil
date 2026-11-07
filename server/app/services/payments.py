"""Payments (Razorpay Payment Gateway test mode, or mock) and payouts (mock; RazorpayX once confirmed)."""
from __future__ import annotations

import hashlib
import hmac
import uuid
from dataclasses import dataclass
from typing import Protocol

import httpx

RAZORPAY_ORDERS_URL = "https://api.razorpay.com/v1/orders"


class PaymentError(RuntimeError):
    pass


@dataclass
class Order:
    provider: str
    order_id: str
    amount_inr: int
    status: str  # created, paid
    key_id: str | None = None


def verify_hmac_sha256(body: bytes, signature: str, secret: str) -> bool:
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return bool(signature) and hmac.compare_digest(expected, signature)


class PaymentProvider(Protocol):
    name: str

    def create_order(self, amount_inr: int, receipt: str) -> Order: ...
    def verify_webhook(self, body: bytes, signature: str) -> bool: ...


class MockPayments:
    """Captures instantly, so the demo checkout completes without Razorpay."""

    name = "mock"
    key_id: str | None = None

    def __init__(self, webhook_secret: str) -> None:
        self._secret = webhook_secret

    def create_order(self, amount_inr: int, receipt: str) -> Order:
        return Order(self.name, f"mock_order_{uuid.uuid4().hex[:16]}", amount_inr, "paid")

    def verify_webhook(self, body: bytes, signature: str) -> bool:
        return verify_hmac_sha256(body, signature, self._secret)


class RazorpayPayments:
    name = "razorpay"

    def __init__(self, key_id: str, key_secret: str, webhook_secret: str, timeout: float = 20.0) -> None:
        if not (key_id and key_secret):
            raise PaymentError("PAYMENT_PROVIDER=razorpay needs RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET")
        self._auth = (key_id, key_secret)
        self.key_id = key_id  # public: the app's Razorpay checkout needs it
        self._webhook_secret = webhook_secret
        self._timeout = timeout

    def create_order(self, amount_inr: int, receipt: str) -> Order:
        try:
            response = httpx.post(RAZORPAY_ORDERS_URL, auth=self._auth, timeout=self._timeout,
                                  json={"amount": amount_inr * 100, "currency": "INR", "receipt": receipt[:40]})
            response.raise_for_status()
            return Order(self.name, response.json()["id"], amount_inr, "created", self.key_id)
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            raise PaymentError(f"Razorpay order failed: {exc}") from exc

    def verify_webhook(self, body: bytes, signature: str) -> bool:
        return verify_hmac_sha256(body, signature, self._webhook_secret)


class PayoutProvider(Protocol):
    name: str

    def payout(self, user_id: uuid.UUID, amount_inr: int, ref: str) -> dict: ...


class MockPayouts:
    name = "mock"

    def payout(self, user_id: uuid.UUID, amount_inr: int, ref: str) -> dict:
        return {"payout_id": f"mock_payout_{uuid.uuid4().hex[:16]}", "status": "processed", "amount_inr": amount_inr}


class RazorpayXPayouts:
    """Placeholder until RazorpayX test mode is confirmed in pre-work (needs contacts + fund accounts)."""

    name = "razorpayx"

    def payout(self, user_id: uuid.UUID, amount_inr: int, ref: str) -> dict:
        raise PaymentError("RazorpayX payouts are not configured; set PAYOUT_PROVIDER=mock")

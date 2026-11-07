"""Phone OTP: Supabase Auth in deploy, a fixed code in dev (test numbers return 123456)."""
from __future__ import annotations

import hmac
from typing import Protocol

import httpx


class OtpError(RuntimeError):
    pass


class OtpProvider(Protocol):
    name: str

    def send(self, phone: str) -> None: ...
    def verify(self, phone: str, code: str) -> bool: ...


class DevOtp:
    name = "dev"

    def __init__(self, code: str) -> None:
        self._code = code

    def send(self, phone: str) -> None:
        return None

    def verify(self, phone: str, code: str) -> bool:
        return hmac.compare_digest(self._code, code or "")


class SupabaseOtp:
    name = "supabase"

    def __init__(self, url: str, anon_key: str, timeout: float = 15.0) -> None:
        if not (url and anon_key):
            raise OtpError("AUTH_PROVIDER=supabase needs SUPABASE_URL and SUPABASE_ANON_KEY")
        self._base = url.rstrip("/") + "/auth/v1"
        self._headers = {"apikey": anon_key}
        self._timeout = timeout

    def send(self, phone: str) -> None:
        try:
            httpx.post(f"{self._base}/otp", json={"phone": phone}, headers=self._headers,
                       timeout=self._timeout).raise_for_status()
        except httpx.HTTPError as exc:
            raise OtpError(f"OTP send failed: {exc}") from exc

    def verify(self, phone: str, code: str) -> bool:
        try:
            response = httpx.post(f"{self._base}/verify", json={"phone": phone, "token": code, "type": "sms"},
                                  headers=self._headers, timeout=self._timeout)
        except httpx.HTTPError as exc:
            raise OtpError(f"OTP verify failed: {exc}") from exc
        return response.status_code == 200

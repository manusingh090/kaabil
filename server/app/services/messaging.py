"""SMS reminders and the WhatsApp Cloud API bridge."""
from __future__ import annotations

import hashlib
import hmac
import logging
from typing import Protocol

import httpx

log = logging.getLogger("kaabil.messaging")


class MessagingUnavailable(RuntimeError):
    pass


# ---------------------------------------------------------------- SMS

class SmsSender(Protocol):
    name: str

    def send(self, to_phone: str, text: str) -> None: ...


class ConsoleSms:
    """Dev provider: logs and remembers messages (tests read .sent)."""

    name = "console"

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    def send(self, to_phone: str, text: str) -> None:
        self.sent.append((to_phone, text))
        log.info("SMS to %s: %s", to_phone[:-4] + "XXXX", text)


class TwilioSms:
    name = "twilio"

    def __init__(self, account_sid: str, auth_token: str, sender: str) -> None:
        self._sid, self._token, self._from = account_sid, auth_token, sender

    def send(self, to_phone: str, text: str) -> None:
        url = f"https://api.twilio.com/2010-04-01/Accounts/{self._sid}/Messages.json"
        try:
            httpx.post(url, auth=(self._sid, self._token), data={"To": to_phone, "From": self._from, "Body": text},
                       timeout=20).raise_for_status()
        except httpx.HTTPError as exc:
            raise MessagingUnavailable(f"Twilio SMS failed: {exc}") from exc


class ExotelSms:
    name = "exotel"

    def __init__(self, account_sid: str, auth_token: str, sender: str) -> None:
        self._sid, self._token, self._from = account_sid, auth_token, sender

    def send(self, to_phone: str, text: str) -> None:
        url = f"https://api.exotel.com/v1/Accounts/{self._sid}/Sms/send"
        try:
            httpx.post(url, auth=(self._sid, self._token), data={"From": self._from, "To": to_phone, "Body": text},
                       timeout=20).raise_for_status()
        except httpx.HTTPError as exc:
            raise MessagingUnavailable(f"Exotel SMS failed: {exc}") from exc


# ---------------------------------------------------------------- WhatsApp Cloud API

class WhatsAppClient:
    name = "whatsapp"

    def __init__(self, token: str, phone_number_id: str, app_secret: str, graph_version: str, allow_unsigned: bool) -> None:
        self._token = token
        self._phone_number_id = phone_number_id
        self._app_secret = app_secret
        self._base = f"https://graph.facebook.com/{graph_version}"
        self._allow_unsigned = allow_unsigned

    @property
    def configured(self) -> bool:
        return bool(self._token and self._phone_number_id)

    def verify_signature(self, body: bytes, header: str | None) -> bool:
        if not self._app_secret:
            return self._allow_unsigned
        expected = "sha256=" + hmac.new(self._app_secret.encode(), body, hashlib.sha256).hexdigest()
        return bool(header) and hmac.compare_digest(expected, header)

    def _post_message(self, payload: dict) -> dict:
        if not self.configured:
            raise MessagingUnavailable("WhatsApp is not configured")
        try:
            response = httpx.post(f"{self._base}/{self._phone_number_id}/messages", timeout=20,
                                  headers={"Authorization": f"Bearer {self._token}"},
                                  json={"messaging_product": "whatsapp", **payload})
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError as exc:
            raise MessagingUnavailable(f"WhatsApp send failed: {exc}") from exc

    def send_text(self, to_wa_id: str, text: str) -> dict:
        return self._post_message({"to": to_wa_id, "type": "text", "text": {"body": text}})

    def send_template(self, to_wa_id: str, name: str = "hello_world", lang: str = "en_US") -> dict:
        return self._post_message({"to": to_wa_id, "type": "template",
                                   "template": {"name": name, "language": {"code": lang}}})

    def download_media(self, media_id: str) -> tuple[bytes, str]:
        if not self.configured:
            raise MessagingUnavailable("WhatsApp is not configured")
        headers = {"Authorization": f"Bearer {self._token}"}
        try:
            meta = httpx.get(f"{self._base}/{media_id}", headers=headers, timeout=20)
            meta.raise_for_status()
            info = meta.json()
            media = httpx.get(info["url"], headers=headers, timeout=60)
            media.raise_for_status()
            return media.content, info.get("mime_type", "application/octet-stream")
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            raise MessagingUnavailable(f"WhatsApp media download failed: {exc}") from exc

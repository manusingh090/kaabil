"""WhatsApp Business Cloud API (Meta): send messages, upload and download media, read the webhook.

HTTP calls and payload shapes only, no business logic. See server/WHATSAPP.md for setup.

API reference: https://developers.facebook.com/docs/whatsapp/cloud-api
- POST /{version}/{phone_number_id}/messages   JSON; returns {"messages": [{"id": "wamid..."}]}
- POST /{version}/{phone_number_id}/media      multipart (file, type, messaging_product); returns {"id"}
- GET  /{version}/{media_id}                   returns {"url", "mime_type", "sha256", "file_size"}
- GET  <that url> with the same bearer token   returns the bytes

Privacy: phone numbers are personal data. They are kept out of `repr`, logs and error messages
(`mask_phone` shows only the last 4 digits), and the token is never logged.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from types import TracebackType
from typing import Any, Literal, Protocol, Self, cast
from urllib.parse import urlsplit

import httpx

logger = logging.getLogger(__name__)

# WhatsApp's limits for interactive messages (Cloud API docs, "Interactive messages").
MAX_TEXT_CHARS = 4096
MAX_BUTTONS = 3
MAX_BUTTON_TITLE = 20
MAX_BUTTON_ID = 256
MAX_BUTTON_BODY = 1024
MAX_LIST_ROWS = 10
MAX_LIST_SECTIONS = 10
MAX_LIST_BUTTON = 20
MAX_ROW_TITLE = 24
MAX_ROW_DESCRIPTION = 72
MAX_ROW_ID = 200
MAX_SECTION_TITLE = 24
MAX_HEADER = 60
MAX_FOOTER = 60
MAX_TEMPLATE_PARAM = 1024

AUDIO_TYPES = frozenset({"audio/ogg", "audio/mpeg", "audio/aac", "audio/amr", "audio/mp4"})
"""Audio WhatsApp accepts. WAV is not one of them: convert first (OGG/Opus plays as a voice note)."""
MAX_AUDIO_BYTES = 16 * 1024 * 1024
MAX_DOWNLOAD_BYTES = 16 * 1024 * 1024
"""Voice notes and photos users send are well under this; anything bigger is refused."""
MEDIA_HOSTS = ("fbsbx.com", "facebook.com", "fbcdn.net", "whatsapp.net")
"""Media links must be on Meta's hosts, so the bearer token is never sent anywhere else."""

WINDOW_CLOSED = 131047
"""Meta's error code when more than 24 hours passed since the user's last message: send a template."""
RATE_LIMITED = frozenset({4, 80007, 130429, 131048, 131056})
AUTH_FAILED = frozenset({0, 190})


# ---------------------------------------------------------------- errors


class WhatsAppError(Exception):
    """WhatsApp failed or could not be reached. `status` is the HTTP status (None for network
    errors); `code` is Meta's error code when it sent one."""

    def __init__(self, message: str, status: int | None = None, code: int | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.code = code


class WhatsAppWindowClosed(WhatsAppError):
    """The 24-hour customer service window is closed: only an approved template may be sent."""


class WhatsAppRateLimited(WhatsAppError):
    """Too many messages; try again later."""


class WhatsAppAuthError(WhatsAppError):
    """The access token is wrong or expired."""


class WhatsAppLimitError(ValueError):
    """The message breaks one of WhatsApp's limits (too many buttons, a title too long...).
    Raised before anything is sent."""


# ---------------------------------------------------------------- outgoing message parts


@dataclass(frozen=True)
class Button:
    """A reply button. WhatsApp sends `id` back when the user taps it."""

    id: str
    title: str


@dataclass(frozen=True)
class ListRow:
    id: str
    title: str
    description: str | None = None


@dataclass(frozen=True)
class ListSection:
    rows: tuple[ListRow, ...]
    title: str | None = None


@dataclass(frozen=True)
class Media:
    content: bytes = field(repr=False)
    mime_type: str
    sha256: str | None = None


class WhatsAppSender(Protocol):
    """What other services need to message someone on WhatsApp. `to` is an E.164 number
    (`+919800000001`) held in memory only. Each call returns WhatsApp's message id (`wamid...`)."""

    async def send_text(self, to: str, text: str) -> str: ...

    async def send_template(
        self, to: str, name: str, language: str, parameters: Sequence[str] = ()
    ) -> str: ...

    async def send_buttons(
        self, to: str, body: str, buttons: Sequence[Button], *, header: str | None = None
    ) -> str: ...

    async def send_list(
        self,
        to: str,
        body: str,
        button: str,
        sections: Sequence[ListSection],
        *,
        header: str | None = None,
    ) -> str: ...

    async def send_audio(self, to: str, audio: bytes, mime_type: str) -> str: ...


def mask_phone(phone: str) -> str:
    """For logs: only the last 4 digits."""
    digits = "".join(ch for ch in phone if ch.isdigit())
    return f"***{digits[-4:]}" if len(digits) >= 4 else "***"


def _to(phone: str) -> str:
    """WhatsApp wants the number as digits with the country code and no plus."""
    digits = phone.removeprefix("+")
    if not digits.isdigit() or not 8 <= len(digits) <= 15:
        raise WhatsAppLimitError("Recipient must be an international number such as +919800000001")
    return digits


def _check(value: str, limit: int, what: str, *, required: bool = True) -> str:
    if required and not value.strip():
        raise WhatsAppLimitError(f"{what} is empty")
    if len(value) > limit:
        raise WhatsAppLimitError(f"{what} is longer than {limit} characters")
    return value


# ---------------------------------------------------------------- the client


class WhatsAppClient:
    """Async client for one WhatsApp business phone number. Implements `WhatsAppSender`."""

    def __init__(
        self,
        token: str,
        phone_number_id: str,
        *,
        api_version: str = "v23.0",
        base_url: str = "https://graph.facebook.com",
        timeout_s: float = 15.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not token or not phone_number_id:
            raise ValueError("WhatsApp is not configured (set WHATSAPP_TOKEN and WHATSAPP_PHONE_NUMBER_ID)")
        self.phone_number_id = phone_number_id
        self._version = api_version
        self._http = httpx.AsyncClient(
            base_url=base_url,
            headers={"Authorization": f"Bearer {token}"},
            timeout=timeout_s,
            transport=transport,
            follow_redirects=False,
        )

    def __repr__(self) -> str:
        return f"WhatsAppClient(phone_number_id={self.phone_number_id!r})"

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._http.aclose()

    # ------------------------------------------------------------ sending

    async def send_text(self, to: str, text: str) -> str:
        _check(text, MAX_TEXT_CHARS, "Text")
        return await self._send(to, "text", {"text": {"preview_url": False, "body": text}})

    async def send_template(self, to: str, name: str, language: str, parameters: Sequence[str] = ()) -> str:
        """An approved template, the only kind allowed outside the 24-hour window. `parameters` fill
        the body's {{1}}, {{2}}... in order."""
        _check(name, 512, "Template name")
        _check(language, 15, "Template language")
        template: dict[str, Any] = {"name": name, "language": {"code": language}}
        if parameters:
            template["components"] = [
                {
                    "type": "body",
                    "parameters": [
                        {"type": "text", "text": _check(p, MAX_TEMPLATE_PARAM, "Template parameter")}
                        for p in parameters
                    ],
                }
            ]
        return await self._send(to, "template", {"template": template})

    async def send_buttons(
        self, to: str, body: str, buttons: Sequence[Button], *, header: str | None = None
    ) -> str:
        """Up to 3 reply buttons (titles at most 20 characters, ids unique)."""
        if not 1 <= len(buttons) <= MAX_BUTTONS:
            raise WhatsAppLimitError(f"Send 1 to {MAX_BUTTONS} buttons")
        ids = [_check(b.id, MAX_BUTTON_ID, "Button id") for b in buttons]
        titles = [_check(b.title, MAX_BUTTON_TITLE, "Button title") for b in buttons]
        if len(set(ids)) != len(ids) or len(set(titles)) != len(titles):
            raise WhatsAppLimitError("Button ids and titles must be unique")
        interactive: dict[str, Any] = {
            "type": "button",
            "body": {"text": _check(body, MAX_BUTTON_BODY, "Body")},
            "action": {
                "buttons": [
                    {"type": "reply", "reply": {"id": i, "title": t}}
                    for i, t in zip(ids, titles, strict=True)
                ]
            },
        }
        if header is not None:
            interactive["header"] = {"type": "text", "text": _check(header, MAX_HEADER, "Header")}
        return await self._send(to, "interactive", {"interactive": interactive})

    async def send_list(
        self,
        to: str,
        body: str,
        button: str,
        sections: Sequence[ListSection],
        *,
        header: str | None = None,
    ) -> str:
        """A menu: `button` opens it; at most 10 rows in all (titles 24, descriptions 72 characters)."""
        if not 1 <= len(sections) <= MAX_LIST_SECTIONS:
            raise WhatsAppLimitError(f"Send 1 to {MAX_LIST_SECTIONS} sections")
        rows = [row for section in sections for row in section.rows]
        if not 1 <= len(rows) <= MAX_LIST_ROWS:
            raise WhatsAppLimitError(f"A list has 1 to {MAX_LIST_ROWS} rows in all")
        if any(not section.rows for section in sections):
            raise WhatsAppLimitError("Every section needs a row")
        if len({row.id for row in rows}) != len(rows):
            raise WhatsAppLimitError("Row ids must be unique")
        if len(sections) > 1 and any(not s.title for s in sections):
            raise WhatsAppLimitError("Sections need titles when there is more than one")
        out_sections = []
        for section in sections:
            out: dict[str, Any] = {"rows": [_row(row) for row in section.rows]}
            if section.title:
                out["title"] = _check(section.title, MAX_SECTION_TITLE, "Section title")
            out_sections.append(out)
        interactive: dict[str, Any] = {
            "type": "list",
            "body": {"text": _check(body, MAX_TEXT_CHARS, "Body")},
            "action": {"button": _check(button, MAX_LIST_BUTTON, "List button"), "sections": out_sections},
        }
        if header is not None:
            interactive["header"] = {"type": "text", "text": _check(header, MAX_HEADER, "Header")}
        return await self._send(to, "interactive", {"interactive": interactive})

    async def send_audio(self, to: str, audio: bytes, mime_type: str) -> str:
        """Upload the audio, then send it by its media id. OGG/Opus shows as a voice note."""
        media_id = await self.upload_media(audio, mime_type)
        return await self._send(to, "audio", {"audio": {"id": media_id}})

    async def upload_media(self, content: bytes, mime_type: str, filename: str = "audio") -> str:
        base = mime_type.split(";")[0].strip().lower()
        if base not in AUDIO_TYPES:
            raise WhatsAppLimitError(
                f"WhatsApp does not accept {base} audio; use one of {sorted(AUDIO_TYPES)}"
            )
        if not content:
            raise WhatsAppLimitError("Audio is empty")
        if len(content) > MAX_AUDIO_BYTES:
            raise WhatsAppLimitError("Audio is larger than 16 MB")
        body = await self._request(
            "POST",
            f"/{self._version}/{self.phone_number_id}/media",
            "media upload",
            data={"messaging_product": "whatsapp", "type": mime_type},
            files={"file": (filename, content, mime_type)},
        )
        media_id = body.get("id")
        if not isinstance(media_id, str) or not media_id:
            raise WhatsAppError("WhatsApp media upload returned no id")
        return media_id

    # ------------------------------------------------------------ receiving media

    async def download_media(self, media_id: str, *, max_bytes: int = MAX_DOWNLOAD_BYTES) -> Media:
        """The bytes of a voice note or photo a user sent (the id comes from the webhook)."""
        if not media_id.isdigit():
            raise WhatsAppLimitError("Media id must be digits")
        meta = await self._request("GET", f"/{self._version}/{media_id}", "media lookup")
        url = meta.get("url")
        if not isinstance(url, str) or not _on_meta_host(url):
            raise WhatsAppError("WhatsApp media lookup returned an unexpected link")
        size = meta.get("file_size")
        if isinstance(size, int) and size > max_bytes:
            raise WhatsAppLimitError(f"Media is larger than {max_bytes} bytes")
        try:
            async with self._http.stream("GET", url) as response:
                if response.status_code >= 400:
                    raise WhatsAppError(
                        f"WhatsApp media download answered {response.status_code}",
                        status=response.status_code,
                    )
                chunks: list[bytes] = []
                total = 0
                async for chunk in response.aiter_bytes():
                    total += len(chunk)
                    if total > max_bytes:
                        raise WhatsAppLimitError(f"Media is larger than {max_bytes} bytes")
                    chunks.append(chunk)
        except httpx.TimeoutException as ex:
            raise WhatsAppError("WhatsApp media download timed out") from ex
        except httpx.HTTPError as ex:
            raise WhatsAppError(f"WhatsApp media download failed: {type(ex).__name__}") from ex
        content = b"".join(chunks)
        sha = meta.get("sha256")
        if isinstance(sha, str) and sha and hashlib.sha256(content).hexdigest() != sha:
            raise WhatsAppError("WhatsApp media did not match its checksum")
        return Media(
            content=content,
            mime_type=str(meta.get("mime_type") or "application/octet-stream"),
            sha256=sha if isinstance(sha, str) else None,
        )

    # ------------------------------------------------------------ plumbing

    async def _send(self, to: str, kind: str, part: dict[str, Any]) -> str:
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": _to(to),
            "type": kind,
        }
        body = await self._request(
            "POST",
            f"/{self._version}/{self.phone_number_id}/messages",
            f"send {kind}",
            json={**payload, **part},
        )
        messages = body.get("messages")
        if not isinstance(messages, list) or not messages or not isinstance(messages[0], dict):
            raise WhatsAppError("WhatsApp accepted the message but returned no id")
        message_id = messages[0].get("id")
        if not isinstance(message_id, str):
            raise WhatsAppError("WhatsApp accepted the message but returned no id")
        logger.info("WhatsApp %s sent to %s", kind, mask_phone(to))
        return message_id

    async def _request(self, method: str, path: str, what: str, **kwargs: Any) -> dict[str, Any]:
        try:
            response = await self._http.request(method, path, **kwargs)
        except httpx.TimeoutException as ex:
            raise WhatsAppError(f"WhatsApp {what} timed out") from ex
        except httpx.HTTPError as ex:
            raise WhatsAppError(f"WhatsApp {what} could not be reached: {type(ex).__name__}") from ex
        try:
            body = response.json()
        except ValueError:
            body = None
        if response.status_code >= 400:
            raise _error(what, response.status_code, body)
        if not isinstance(body, dict):
            raise WhatsAppError(f"WhatsApp {what} returned unexpected JSON", status=response.status_code)
        return body


def _row(row: ListRow) -> dict[str, Any]:
    out = {"id": _check(row.id, MAX_ROW_ID, "Row id"), "title": _check(row.title, MAX_ROW_TITLE, "Row title")}
    if row.description:
        out["description"] = _check(row.description, MAX_ROW_DESCRIPTION, "Row description")
    return out


def _on_meta_host(url: str) -> bool:
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    return parts.scheme == "https" and any(host == h or host.endswith("." + h) for h in MEDIA_HOSTS)


def _error(what: str, status: int, body: object) -> WhatsAppError:
    """A typed error from Meta's `{"error": {"code", "message"}}`. Meta's message is left out: it can
    repeat the recipient's number."""
    code = None
    if isinstance(body, dict) and isinstance(body.get("error"), dict):
        raw = body["error"].get("code")
        code = raw if isinstance(raw, int) else None
    message = f"WhatsApp {what} answered {status}" + (f" (code {code})" if code is not None else "")
    if code == WINDOW_CLOSED:
        return WhatsAppWindowClosed(message, status=status, code=code)
    if code in RATE_LIMITED or status == 429:
        return WhatsAppRateLimited(message, status=status, code=code)
    if code in AUTH_FAILED or status == 401:
        return WhatsAppAuthError(message, status=status, code=code)
    return WhatsAppError(message, status=status, code=code)


# ---------------------------------------------------------------- the webhook


def signature_ok(raw_body: bytes, header: str | None, app_secret: str) -> bool:
    """`X-Hub-Signature-256` is `sha256=` plus the HMAC-SHA256 of the raw body keyed by the app secret."""
    if not header or not app_secret or not header.startswith("sha256="):
        return False
    expected = hmac.new(app_secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("sha256=").strip().lower())


InboundKind = Literal["text", "button", "list", "audio", "image", "location", "unsupported"]
DeliveryStatus = Literal["sent", "delivered", "read", "failed"]


@dataclass(frozen=True)
class InboundMessage:
    """One message a user sent. `from_phone` is E.164 (`+919800000001`), for replying only: never
    store or log it."""

    id: str
    from_phone: str = field(repr=False)
    kind: InboundKind
    sent_at: datetime
    raw_type: str
    profile_name: str | None = field(default=None, repr=False)
    text: str | None = field(default=None, repr=False)
    """Text body, or a photo's caption."""
    reply_id: str | None = None
    """The id of the tapped button or list row."""
    reply_title: str | None = None
    media_id: str | None = None
    mime_type: str | None = None
    voice: bool = False
    """True for a voice note recorded in WhatsApp (not a forwarded audio file)."""
    latitude: float | None = field(default=None, repr=False)
    longitude: float | None = field(default=None, repr=False)
    place_name: str | None = field(default=None, repr=False)
    context_id: str | None = None
    """When the user replied to one of our messages: that message's id."""


@dataclass(frozen=True)
class StatusUpdate:
    """What happened to a message we sent."""

    message_id: str
    status: DeliveryStatus
    recipient_phone: str = field(repr=False)
    at: datetime
    error_code: int | None = None
    error_title: str | None = None


@dataclass(frozen=True)
class WebhookEvents:
    messages: tuple[InboundMessage, ...] = ()
    statuses: tuple[StatusUpdate, ...] = ()


def parse_webhook(payload: object, phone_number_id: str | None = None) -> WebhookEvents:
    """Messages and status updates in a webhook body. Changes for another phone number (when
    `phone_number_id` is given) and malformed parts are skipped, never raised."""
    messages: list[InboundMessage] = []
    statuses: list[StatusUpdate] = []
    if not isinstance(payload, dict) or payload.get("object") != "whatsapp_business_account":
        return WebhookEvents()
    for entry in _dicts(payload.get("entry")):
        for change in _dicts(entry.get("changes")):
            value = change.get("value")
            if change.get("field") != "messages" or not isinstance(value, dict):
                continue
            metadata = value.get("metadata")
            ours = metadata.get("phone_number_id") if isinstance(metadata, dict) else None
            if phone_number_id is not None and ours != phone_number_id:
                continue
            names = {
                str(c.get("wa_id")): str(c["profile"].get("name"))
                for c in _dicts(value.get("contacts"))
                if isinstance(c.get("profile"), dict) and c["profile"].get("name")
            }
            for raw in _dicts(value.get("messages")):
                message = _message(raw, names)
                if message is not None:
                    messages.append(message)
            for raw in _dicts(value.get("statuses")):
                status = _status(raw)
                if status is not None:
                    statuses.append(status)
    return WebhookEvents(messages=tuple(messages), statuses=tuple(statuses))


def _dicts(value: object) -> list[dict[str, Any]]:
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def _str(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


def _phone(wa_id: object) -> str | None:
    if not isinstance(wa_id, str) or not wa_id.isdigit() or not 8 <= len(wa_id) <= 15:
        return None
    return "+" + wa_id


def _time(value: object) -> datetime:
    try:
        return datetime.fromtimestamp(int(str(value)), UTC)
    except (TypeError, ValueError, OverflowError, OSError):
        return datetime.now(UTC)


def _part(raw: dict[str, Any], key: str) -> dict[str, Any]:
    value = raw.get(key)
    return value if isinstance(value, dict) else {}


def _message(raw: dict[str, Any], names: dict[str, str]) -> InboundMessage | None:
    message_id = _str(raw.get("id"))
    phone = _phone(raw.get("from"))
    raw_type = _str(raw.get("type")) or "unknown"
    if message_id is None or phone is None:
        return None
    base: dict[str, Any] = {
        "id": message_id,
        "from_phone": phone,
        "sent_at": _time(raw.get("timestamp")),
        "raw_type": raw_type,
        "profile_name": names.get(phone[1:]),
        "context_id": _str(_part(raw, "context").get("id")),
    }
    if raw_type == "text":
        return InboundMessage(kind="text", text=_str(_part(raw, "text").get("body")), **base)
    if raw_type == "interactive":
        interactive = _part(raw, "interactive")
        if interactive.get("type") == "button_reply":
            reply = _part(interactive, "button_reply")
            kind: InboundKind = "button"
        elif interactive.get("type") == "list_reply":
            reply = _part(interactive, "list_reply")
            kind = "list"
        else:
            return InboundMessage(kind="unsupported", **base)
        return InboundMessage(
            kind=kind, reply_id=_str(reply.get("id")), reply_title=_str(reply.get("title")), **base
        )
    if raw_type == "button":  # a quick-reply button on a template
        button = _part(raw, "button")
        return InboundMessage(
            kind="button", reply_id=_str(button.get("payload")), reply_title=_str(button.get("text")), **base
        )
    if raw_type in {"audio", "image"}:
        media = _part(raw, raw_type)
        return InboundMessage(
            kind="audio" if raw_type == "audio" else "image",
            media_id=_str(media.get("id")),
            mime_type=_str(media.get("mime_type")),
            voice=media.get("voice") is True,
            text=_str(media.get("caption")),
            **base,
        )
    if raw_type == "location":
        location = _part(raw, "location")
        lat, lng = location.get("latitude"), location.get("longitude")
        if not isinstance(lat, int | float) or not isinstance(lng, int | float):
            return InboundMessage(kind="unsupported", **base)
        return InboundMessage(
            kind="location",
            latitude=float(lat),
            longitude=float(lng),
            place_name=_str(location.get("name")) or _str(location.get("address")),
            **base,
        )
    return InboundMessage(kind="unsupported", **base)


def _status(raw: dict[str, Any]) -> StatusUpdate | None:
    message_id = _str(raw.get("id"))
    status = raw.get("status")
    phone = _phone(raw.get("recipient_id"))
    if message_id is None or phone is None or status not in {"sent", "delivered", "read", "failed"}:
        return None
    errors = _dicts(raw.get("errors"))
    code = errors[0].get("code") if errors else None
    return StatusUpdate(
        message_id=message_id,
        status=cast(DeliveryStatus, status),
        recipient_phone=phone,
        at=_time(raw.get("timestamp")),
        error_code=code if isinstance(code, int) else None,
        error_title=_str(errors[0].get("title")) if errors else None,
    )

"""WhatsApp: the webhook's logic, and routing each message to the bot that owns its sender.

- `verify_handshake` answers Meta's GET check with the challenge when the verify token matches.
- `receive` checks the signature over the raw body, records delivery statuses, and records each new
  message once (Meta retries a webhook until it gets 200, so the same message id can come again).
- `process` (run after the 200 has gone back) gives each new message to the first handler whose
  `match` says yes. Later phases register their bots in front of the default handler, e.g.
  "a registered parent phone goes to the parent bot", "anyone else goes to the local jobs bot".

Phone numbers: the database gets only the keyed hash (the same as `users.phone_hash`) and the last 4
digits. The full number lives in memory, on `Sender`, just long enough to reply.
"""

from __future__ import annotations

import hmac
import json
import logging
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Protocol

from kaabil.core.config import Settings, WhatsAppSettings
from kaabil.core.http import ApiError
from kaabil.integrations.whatsapp import (
    InboundMessage,
    StatusUpdate,
    WhatsAppClient,
    WhatsAppSender,
    mask_phone,
    parse_webhook,
    signature_ok,
)
from kaabil.models import WhatsAppInbound, WhatsAppStatus
from kaabil.repositories.mongo import Db, new_id
from kaabil.repositories.whatsapp_repository import WhatsAppRepository
from kaabil.services.auth_service import hash_phone
from kaabil.shared.common import utcnow

logger = logging.getLogger(__name__)

MAX_WEBHOOK_BYTES = 1024 * 1024
"""Meta's webhook bodies are a few kilobytes; anything near this is not from Meta."""

COMING_SOON = "Kaabil on WhatsApp is coming soon. Please use the Kaabil app for now."


@dataclass(frozen=True)
class Sender:
    """Who sent a message. `phone` (E.164) is for replying only: never store or log it."""

    phone: str = field(repr=False)
    phone_hash: str
    phone_last4: str
    profile_name: str | None = field(default=None, repr=False)


class InboundHandler(Protocol):
    """A bot that answers some senders. `name` is recorded with each message it handles."""

    name: str

    async def match(self, sender: Sender) -> bool:
        """True when this handler owns messages from this sender."""
        ...

    async def handle(self, message: InboundMessage, sender: Sender) -> None: ...


class ComingSoonHandler:
    """The default: anyone gets one short line, while the parent and local jobs bots are built."""

    name = "coming_soon"

    def __init__(self, whatsapp: WhatsAppSender | None) -> None:
        self._whatsapp = whatsapp

    async def match(self, sender: Sender) -> bool:
        return True

    async def handle(self, message: InboundMessage, sender: Sender) -> None:
        if self._whatsapp is None or message.raw_type == "reaction":
            return  # nothing to send with, or an emoji reaction that needs no answer
        await self._whatsapp.send_text(sender.phone, COMING_SOON)


@dataclass(frozen=True)
class Received:
    """A new message to hand to a bot after the webhook has answered."""

    message: InboundMessage
    sender: Sender


class WhatsAppService:
    def __init__(
        self,
        repo: WhatsAppRepository,
        settings: WhatsAppSettings,
        phone_salt: str,
        sender: WhatsAppSender | None,
    ) -> None:
        self._repo = repo
        self._settings = settings
        self._salt = phone_salt
        self.sender = sender
        """The client for sending, or None when WhatsApp sending is not configured."""
        self._handlers: list[InboundHandler] = []
        self._default: InboundHandler = ComingSoonHandler(sender)

    # ------------------------------------------------------------ handlers

    def register(self, handler: InboundHandler) -> None:
        """Add a bot. Handlers are asked in the order registered; the default handler comes last."""
        if any(h.name == handler.name for h in self._handlers):
            raise ValueError(f"A WhatsApp handler named {handler.name} is already registered")
        self._handlers.append(handler)

    def set_default(self, handler: InboundHandler) -> None:
        """Replace the handler for senders no other handler matches."""
        self._default = handler

    async def route(self, sender: Sender) -> InboundHandler:
        for handler in self._handlers:
            if await handler.match(sender):
                return handler
        return self._default

    def sender_of(self, phone: str, profile_name: str | None = None) -> Sender:
        return Sender(
            phone=phone,
            phone_hash=hash_phone(phone, self._salt),
            phone_last4=phone[-4:],
            profile_name=profile_name,
        )

    # ------------------------------------------------------------ webhook

    def verify_handshake(self, mode: str | None, token: str | None, challenge: str | None) -> str:
        """Meta's subscription check: echo the challenge when the verify token matches."""
        expected = self._settings.verify_token
        if (
            not expected
            or mode != "subscribe"
            or token is None
            or challenge is None
            or not hmac.compare_digest(token.encode(), expected.encode())
        ):
            raise ApiError(403, "forbidden", "Verification failed")
        return challenge

    async def receive(self, raw_body: bytes, signature: str | None) -> list[Received]:
        """Check the signature, record statuses and new messages; returns the new messages only."""
        secret = self._settings.app_secret
        if not secret:
            raise ApiError(503, "whatsapp_unconfigured", "WhatsApp is not set up on this server")
        if not signature_ok(raw_body, signature, secret):
            raise ApiError(401, "bad_signature", "The webhook signature does not match")
        try:
            payload = json.loads(raw_body)
        except ValueError as ex:
            raise ApiError(400, "bad_payload", "The webhook body is not JSON") from ex
        events = parse_webhook(payload, self._settings.phone_number_id)
        for status in events.statuses:
            await self._record_status(status)
        new: list[Received] = []
        for message in events.messages:
            sender = self.sender_of(message.from_phone, message.profile_name)
            if await self._repo.add_inbound(self._inbound(message, sender)):
                new.append(Received(message, sender))
            else:
                logger.info("WhatsApp message from %s already received", mask_phone(sender.phone))
        return new

    async def process(self, received: Sequence[Received]) -> None:
        """Give each new message to its handler. A failing handler is recorded, never raised."""
        for item in received:
            handler = await self.route(item.sender)
            try:
                await handler.handle(item.message, item.sender)
            except Exception as ex:
                logger.warning(
                    "WhatsApp handler %s failed for %s: %s",
                    handler.name,
                    mask_phone(item.sender.phone),
                    type(ex).__name__,
                )
                await self._repo.finish_inbound(item.message.id, "failed", handler.name, type(ex).__name__)
            else:
                await self._repo.finish_inbound(item.message.id, "handled", handler.name)

    async def _record_status(self, status: StatusUpdate) -> None:
        sender = self.sender_of(status.recipient_phone)
        await self._repo.add_status(
            WhatsAppStatus(
                id=new_id(),
                wa_message_id=status.message_id,
                status=status.status,
                phone_hash=sender.phone_hash,
                phone_last4=sender.phone_last4,
                at=status.at,
                error_code=status.error_code,
                error_title=status.error_title[:200] if status.error_title else None,
            )
        )

    @staticmethod
    def _inbound(message: InboundMessage, sender: Sender) -> WhatsAppInbound:
        return WhatsAppInbound(
            id=new_id(),
            wa_message_id=message.id,
            phone_hash=sender.phone_hash,
            phone_last4=sender.phone_last4,
            kind=message.kind,
            raw_type=message.raw_type[:40],
            sent_at=message.sent_at,
            received_at=utcnow(),
            media_id=message.media_id[:128] if message.media_id else None,
            reply_id=message.reply_id[:256] if message.reply_id else None,
        )


@asynccontextmanager
async def whatsapp_runtime(db: Db, settings: Settings) -> AsyncIterator[WhatsAppService]:
    """The app's one WhatsApp service (handlers are registered on it), with a sending client when
    WHATSAPP_TOKEN and WHATSAPP_PHONE_NUMBER_ID are set; closed at shutdown."""
    s = settings.whatsapp
    client = None
    if s.can_send and s.token and s.phone_number_id:
        client = WhatsAppClient(
            s.token,
            s.phone_number_id,
            api_version=s.api_version,
            base_url=s.base_url,
            timeout_s=s.timeout_s,
        )
    try:
        yield WhatsAppService(WhatsAppRepository(db), s, settings.phone_salt, client)
    finally:
        if client is not None:
            await client.aclose()

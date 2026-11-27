"""One call to notify a person: in the app, or (for parents) on WhatsApp.

`notify` stores the notification under its unique key first, then sends it. The same key again returns
the stored notification and sends nothing, also after a restart, so a deadline alert or a check-in never
reaches anyone twice. A failed send is recorded on the notification (`failed` with the error), never
raised to the caller.

Channels:
- in_app: stored only; the app shows it when the person uses it (`GET /notifications`). There is no
  push to the phone, by design (simpler; decided 2026-11-27).
- whatsapp: sent by a `ChannelSender` the WhatsApp integration provides; until one is given, the
  notification waits as queued.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal, Protocol

from kaabil.core.http import ApiError
from kaabil.dto.notifications import NotificationOut, NotificationPage
from kaabil.models import Notification
from kaabil.repositories.mongo import Db, new_id
from kaabil.repositories.notification_repository import NotificationRepository
from kaabil.shared.common import utcnow
from kaabil.shared.notifications import Channel, NotificationValues

log = logging.getLogger(__name__)

MAX_PAGE = 100


@dataclass(frozen=True)
class SendOutcome:
    status: Literal["sent", "failed", "queued"]
    error: str | None = None


class ChannelSender(Protocol):
    """Delivers a stored notification on one channel. May raise; the service records the error."""

    async def send(self, notification: Notification) -> SendOutcome: ...


@dataclass(frozen=True)
class PhoneRecipient:
    """Someone without an account (a parent): their phone as stored elsewhere, never the number."""

    phone_hash: str
    phone_last4: str


class InAppSender:
    """Stored is delivered: the app lists it."""

    async def send(self, notification: Notification) -> SendOutcome:
        return SendOutcome("sent")


class NotificationService:
    def __init__(
        self,
        notifications: NotificationRepository,
        senders: Mapping[Channel, ChannelSender],
    ) -> None:
        self._notes = notifications
        self._senders = dict(senders)

    async def notify(
        self,
        *,
        key: str,
        kind: str,
        channel: Channel,
        text_key: str,
        values: NotificationValues | None = None,
        user_id: str | None = None,
        phone: PhoneRecipient | None = None,
    ) -> Notification:
        """Store the notification under `key` and send it once. A known key returns the stored one."""
        notification = Notification(
            id=new_id(),
            key=key,
            kind=kind,
            channel=channel,
            text_key=text_key,
            values=dict(values or {}),
            user_id=user_id,
            phone_hash=phone.phone_hash if phone else None,
            phone_last4=phone.phone_last4 if phone else None,
        )
        stored, created = await self._notes.add_once(notification)
        if not created:
            return stored
        return await self._deliver(stored)

    async def _deliver(self, notification: Notification) -> Notification:
        sender = self._senders.get(notification.channel)
        if sender is None:
            return notification  # waits as queued until this channel has a sender
        try:
            outcome = await sender.send(notification)
        except Exception as exc:
            log.warning("notification %s on %s failed", notification.key, notification.channel, exc_info=True)
            outcome = SendOutcome("failed", f"{type(exc).__name__}: {exc}"[:500])
        if outcome.status == "queued":
            return notification
        updated = await self._notes.set_status(
            notification.id, outcome.status, error=outcome.error, now=utcnow()
        )
        return updated or notification

    # ------------------------------------------------------------------ the signed-in person

    async def page(self, user_id: str, *, limit: int, before: str | None) -> NotificationPage:
        limit = max(1, min(limit, MAX_PAGE))
        items = await self._notes.page_for(user_id, limit=limit + 1, before=before)
        more = len(items) > limit
        items = items[:limit]
        return NotificationPage(
            items=[notification_out(n) for n in items], next_before=items[-1].id if more else None
        )

    async def mark_read(self, user_id: str, notification_id: str) -> NotificationOut:
        found = await self._notes.mark_read(user_id, notification_id)
        if found is None:
            raise ApiError(404, "notification_not_found", "No such notification")
        return notification_out(found)


def notification_out(n: Notification) -> NotificationOut:
    return NotificationOut(
        id=n.id,
        kind=n.kind,
        channel=n.channel,
        text_key=n.text_key,
        values=n.values,
        status=n.status,
        created_at=n.created_at,
        sent_at=n.sent_at,
        read_at=n.read_at,
    )


def make_notification_service(db: Db, *, whatsapp: ChannelSender | None = None) -> NotificationService:
    senders: dict[Channel, ChannelSender] = {"in_app": InAppSender()}
    if whatsapp is not None:
        senders["whatsapp"] = whatsapp
    return NotificationService(NotificationRepository(db), senders)

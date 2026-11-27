"""One call to notify a person in the app, by push or on WhatsApp.

`notify` stores the notification under its unique key first, then sends it. The same key again returns
the stored notification and sends nothing, also after a restart, so a deadline alert or a check-in never
reaches anyone twice. A failed send is recorded on the notification (`failed` with the error), never
raised to the caller.

Channels:
- in_app: stored only; the app lists it (`GET /notifications`).
- push: FCM to each of the user's registered devices; a token FCM no longer knows is removed. Without
  FCM settings, push is skipped and recorded as failed ("push is not configured").
- whatsapp: sent by a `ChannelSender` the WhatsApp integration provides; until one is given, the
  notification waits as queued.
"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Literal, Protocol

from kaabil.core.config import FcmSettings
from kaabil.core.http import ApiError
from kaabil.dto.notifications import DeviceIn, DeviceOut, NotificationOut, NotificationPage
from kaabil.integrations.fcm import FcmClient, FcmError, ServiceAccount
from kaabil.models import Notification
from kaabil.repositories.mongo import Db, new_id
from kaabil.repositories.notification_repository import DeviceRepository, NotificationRepository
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


class PushClient(Protocol):
    """What push needs from FCM (`integrations.fcm.FcmClient`); tests pass a fake."""

    async def send(
        self, token: str, data: Mapping[str, str], *, title: str | None = None, body: str | None = None
    ) -> str: ...


@dataclass(frozen=True)
class PhoneRecipient:
    """Someone without an account (a parent): their phone as stored elsewhere, never the number."""

    phone_hash: str
    phone_last4: str


class InAppSender:
    """Stored is delivered: the app lists it."""

    async def send(self, notification: Notification) -> SendOutcome:
        return SendOutcome("sent")


class PushSender:
    """FCM to every device of the user. Sent when at least one device took it."""

    def __init__(self, devices: DeviceRepository, client: PushClient | None) -> None:
        self._devices = devices
        self._client = client

    async def send(self, notification: Notification) -> SendOutcome:
        if self._client is None:
            return SendOutcome("failed", "push is not configured")
        if notification.user_id is None:
            return SendOutcome("failed", "push needs a user")
        devices = await self._devices.for_user(notification.user_id)
        if not devices:
            return SendOutcome("failed", "no registered device")
        data = push_data(notification)
        errors: list[str] = []
        sent = 0
        for device in devices:
            try:
                await self._client.send(device.token, data)
                sent += 1
            except FcmError as exc:
                if exc.unregistered:
                    await self._devices.forget(device.token)
                    errors.append("device token unregistered (removed)")
                else:
                    errors.append(str(exc))
        if sent:
            return SendOutcome("sent")
        return SendOutcome("failed", "; ".join(errors))


def push_data(notification: Notification) -> dict[str, str]:
    """FCM data values must be strings. The app writes the words from `text_key` and `values` in the
    student's language, and opens the right screen from `kind`."""
    return {
        "notification_id": notification.id,
        "kind": notification.kind,
        "text_key": notification.text_key,
        "values": json.dumps(notification.values, ensure_ascii=False, sort_keys=True),
    }


class NotificationService:
    def __init__(
        self,
        notifications: NotificationRepository,
        devices: DeviceRepository,
        senders: Mapping[Channel, ChannelSender],
    ) -> None:
        self._notes = notifications
        self._devices = devices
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

    async def register_device(self, user_id: str, body: DeviceIn) -> DeviceOut:
        device = await self._devices.register(user_id, body.token, body.platform)
        return DeviceOut(platform=device.platform, last_seen=device.last_seen)

    async def remove_device(self, user_id: str, token: str) -> None:
        if not await self._devices.remove(user_id, token):
            raise ApiError(404, "device_not_found", "This device is not registered to you")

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


def make_notification_service(
    db: Db, push: PushClient | None, *, whatsapp: ChannelSender | None = None
) -> NotificationService:
    devices = DeviceRepository(db)
    senders: dict[Channel, ChannelSender] = {"in_app": InAppSender(), "push": PushSender(devices, push)}
    if whatsapp is not None:
        senders["whatsapp"] = whatsapp
    return NotificationService(NotificationRepository(db), devices, senders)


@asynccontextmanager
async def push_client(settings: FcmSettings) -> AsyncIterator[FcmClient | None]:
    """The FCM client while the app or worker runs; None when FCM is not configured (push is skipped).
    A configured but unreadable service-account file stops the start with a clear error."""
    if not settings.configured:
        yield None
        return
    assert settings.project_id is not None and settings.service_account_file is not None
    account = ServiceAccount.from_file(settings.service_account_file)
    async with FcmClient(settings.project_id, account, timeout_s=settings.timeout_s) as client:
        yield client

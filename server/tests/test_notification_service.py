"""Notification service on MongoDB: sent once per key, failures recorded."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from pydantic import ValidationError

from kaabil.models import Notification
from kaabil.repositories.mongo import Db, connect, ensure_indexes, new_id
from kaabil.services.notification_service import (
    NotificationService,
    PhoneRecipient,
    SendOutcome,
    make_notification_service,
)
from tests.conftest import MONGO_URL

USER = "665f1c2ab3e4d5f6a7b8c9d0"


class FakeWhatsApp:
    def __init__(self, raises: bool = False) -> None:
        self.sent: list[str] = []
        self.raises = raises

    async def send(self, notification: Notification) -> SendOutcome:
        if self.raises:
            raise RuntimeError("WhatsApp is down")
        self.sent.append(notification.key)
        return SendOutcome("sent")


def run_db(name: str, work: Callable[[Db], Awaitable[None]]) -> None:
    async def run() -> None:
        client = connect(MONGO_URL)
        try:
            db = client[name]
            await ensure_indexes(db)
            await work(db)
        finally:
            await client.close()

    asyncio.run(run())


def deadline(service: NotificationService, key: str = "deadline:pm_usp:7d", **extra: Any) -> Any:
    return service.notify(
        key=key,
        kind="deadline",
        channel=extra.pop("channel", "in_app"),
        text_key="deadline.days_left",
        values={"scheme": "PM-USP", "days": 7},
        user_id=extra.pop("user_id", USER),
        **extra,
    )


def test_same_key_is_sent_once_also_after_a_restart(mongo_db_name: str) -> None:
    whatsapp = FakeWhatsApp()
    parent = PhoneRecipient(phone_hash="h" * 64, phone_last4="3210")

    async def send(db: Db) -> Any:
        service = make_notification_service(db, whatsapp=whatsapp)
        return await deadline(service, channel="whatsapp", user_id=None, phone=parent)

    async def work(db: Db) -> None:
        first = await send(db)
        again = await send(db)
        assert first.id == again.id
        both = await asyncio.gather(*(send(db) for _ in range(5)))
        assert {n.id for n in both} == {first.id}

    run_db(mongo_db_name, work)
    run_db(mongo_db_name, send)  # a new client: as after a restart
    assert whatsapp.sent == ["deadline:pm_usp:7d"]


def test_in_app_is_stored_as_sent(mongo_db_name: str) -> None:
    async def work(db: Db) -> None:
        note = await deadline(make_notification_service(db), channel="in_app")
        assert note.status == "sent" and note.error is None

    run_db(mongo_db_name, work)


def test_whatsapp_waits_queued_until_a_sender_exists_and_failures_are_recorded(mongo_db_name: str) -> None:
    parent = PhoneRecipient(phone_hash="h" * 64, phone_last4="3210")

    async def work(db: Db) -> None:
        waiting = await deadline(
            make_notification_service(db), channel="whatsapp", user_id=None, phone=parent
        )
        assert waiting.status == "queued" and waiting.user_id is None and waiting.phone_last4 == "3210"
        whatsapp = FakeWhatsApp()
        sent = await deadline(make_notification_service(db, whatsapp=whatsapp), key="k2", channel="whatsapp")
        assert sent.status == "sent" and whatsapp.sent == ["k2"]
        broken = await deadline(
            make_notification_service(db, whatsapp=FakeWhatsApp(raises=True)),
            key="k3",
            channel="whatsapp",
        )
        assert broken.status == "failed" and broken.error == "RuntimeError: WhatsApp is down"

    run_db(mongo_db_name, work)


def test_recipient_must_be_one_user_or_one_phone() -> None:
    base: dict[str, Any] = {
        "_id": new_id(),
        "key": "k",
        "kind": "deadline",
        "channel": "whatsapp",
        "text_key": "deadline.days_left",
    }
    Notification.model_validate({**base, "user_id": USER})
    Notification.model_validate({**base, "phone_hash": "h" * 64, "phone_last4": "3210"})
    for bad in (
        {},
        {"user_id": USER, "phone_hash": "h" * 64, "phone_last4": "3210"},
        {"phone_hash": "h" * 64},
        {"phone_hash": "h" * 64, "phone_last4": "3210", "channel": "in_app"},
    ):
        with pytest.raises(ValidationError):
            Notification.model_validate({**base, **bad})

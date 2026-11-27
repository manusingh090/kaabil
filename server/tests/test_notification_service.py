"""Notification service on MongoDB with a fake FCM: sent once per key, failures recorded."""

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from kaabil.core.config import load_settings
from kaabil.integrations.fcm import FcmError
from kaabil.models import Notification
from kaabil.repositories.mongo import Db, connect, ensure_indexes, new_id
from kaabil.repositories.notification_repository import DeviceRepository
from kaabil.services.notification_service import (
    NotificationService,
    PhoneRecipient,
    SendOutcome,
    make_notification_service,
    push_client,
    push_data,
)
from tests.conftest import MONGO_URL

USER = "665f1c2ab3e4d5f6a7b8c9d0"


class FakePush:
    """Records sends; tokens in `fail` raise, tokens in `gone` are unregistered."""

    def __init__(self, fail: set[str] | None = None, gone: set[str] | None = None) -> None:
        self.sent: list[tuple[str, dict[str, str]]] = []
        self.fail = fail or set()
        self.gone = gone or set()

    async def send(
        self, token: str, data: Mapping[str, str], *, title: str | None = None, body: str | None = None
    ) -> str:
        if token in self.gone:
            raise FcmError("FCM answered 404 UNREGISTERED", 404, unregistered=True)
        if token in self.fail:
            raise FcmError("FCM answered 503 UNAVAILABLE", 503)
        self.sent.append((token, dict(data)))
        return "projects/p/messages/1"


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
        channel=extra.pop("channel", "push"),
        text_key="deadline.days_left",
        values={"scheme": "PM-USP", "days": 7},
        user_id=extra.pop("user_id", USER),
        **extra,
    )


def test_same_key_is_sent_once_also_after_a_restart(mongo_db_name: str) -> None:
    push = FakePush()

    async def work(db: Db) -> None:
        await DeviceRepository(db).register(USER, "phone-1", "android")
        first = await deadline(make_notification_service(db, push))
        assert first.status == "sent" and first.sent_at is not None
        again = await deadline(make_notification_service(db, push))
        assert again.id == first.id
        both = await asyncio.gather(*(deadline(make_notification_service(db, push)) for _ in range(5)))
        assert {n.id for n in both} == {first.id}
        assert await db["notifications"].count_documents({}) == 1

    run_db(mongo_db_name, work)
    run_db(mongo_db_name, lambda db: _restart_check(db, push))  # a new client: as after a restart
    assert len(push.sent) == 1


async def _restart_check(db: Db, push: FakePush) -> None:
    """A new process (new client, new service) with the same key sends nothing."""
    again = await deadline(make_notification_service(db, push))
    assert again.status == "sent"


def test_push_reaches_every_device_with_data_only(mongo_db_name: str) -> None:
    push = FakePush()

    async def work(db: Db) -> None:
        devices = DeviceRepository(db)
        await devices.register(USER, "phone-1", "android")
        await devices.register(USER, "browser-1", "web")
        await devices.register("665f1c2ab3e4d5f6a7b8c9d1", "someone-else", "web")
        note = await deadline(make_notification_service(db, push))
        assert note.status == "sent"
        assert {token for token, _ in push.sent} == {"phone-1", "browser-1"}
        assert push.sent[0][1] == push_data(note)
        assert push.sent[0][1]["values"] == '{"days": 7, "scheme": "PM-USP"}'

    run_db(mongo_db_name, work)


def test_failed_push_is_recorded_not_raised(mongo_db_name: str) -> None:
    async def work(db: Db) -> None:
        await DeviceRepository(db).register(USER, "phone-1", "android")
        note = await deadline(make_notification_service(db, FakePush(fail={"phone-1"})))
        assert note.status == "failed" and note.error == "FCM answered 503 UNAVAILABLE"
        assert await DeviceRepository(db).for_user(USER), "a passing failure keeps the device"

    run_db(mongo_db_name, work)


def test_unregistered_token_is_removed_and_other_devices_still_get_it(mongo_db_name: str) -> None:
    push = FakePush(gone={"old-phone"})

    async def work(db: Db) -> None:
        devices = DeviceRepository(db)
        await devices.register(USER, "old-phone", "android")
        await devices.register(USER, "new-phone", "android")
        note = await deadline(make_notification_service(db, push))
        assert note.status == "sent"
        assert [d.token for d in await devices.for_user(USER)] == ["new-phone"]
        only_gone = await deadline(make_notification_service(db, FakePush(gone={"new-phone"})), key="k2")
        assert only_gone.status == "failed" and "unregistered" in (only_gone.error or "")
        assert await devices.for_user(USER) == []

    run_db(mongo_db_name, work)


def test_push_without_fcm_or_devices_is_skipped_cleanly(mongo_db_name: str) -> None:
    async def work(db: Db) -> None:
        unconfigured = await deadline(make_notification_service(db, None))
        assert unconfigured.status == "failed" and unconfigured.error == "push is not configured"
        no_device = await deadline(make_notification_service(db, FakePush()), key="k2")
        assert no_device.status == "failed" and no_device.error == "no registered device"

    run_db(mongo_db_name, work)


def test_in_app_is_stored_as_sent(mongo_db_name: str) -> None:
    async def work(db: Db) -> None:
        note = await deadline(make_notification_service(db, None), channel="in_app")
        assert note.status == "sent" and note.error is None

    run_db(mongo_db_name, work)


def test_whatsapp_waits_queued_until_a_sender_exists_and_failures_are_recorded(mongo_db_name: str) -> None:
    parent = PhoneRecipient(phone_hash="h" * 64, phone_last4="3210")

    async def work(db: Db) -> None:
        waiting = await deadline(
            make_notification_service(db, None), channel="whatsapp", user_id=None, phone=parent
        )
        assert waiting.status == "queued" and waiting.user_id is None and waiting.phone_last4 == "3210"
        whatsapp = FakeWhatsApp()
        sent = await deadline(
            make_notification_service(db, None, whatsapp=whatsapp), key="k2", channel="whatsapp"
        )
        assert sent.status == "sent" and whatsapp.sent == ["k2"]
        broken = await deadline(
            make_notification_service(db, None, whatsapp=FakeWhatsApp(raises=True)),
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
        {"phone_hash": "h" * 64, "phone_last4": "3210", "channel": "push"},
    ):
        with pytest.raises(ValidationError):
            Notification.model_validate({**base, **bad})


def test_push_client_is_off_without_settings_and_refuses_a_bad_key_file(tmp_path: Path) -> None:
    settings = load_settings({"FCM_PROJECT_ID": "kaabil-test"})
    assert not settings.fcm.configured

    async def run() -> None:
        async with push_client(settings.fcm) as client:
            assert client is None
        bad = load_settings(
            {"FCM_PROJECT_ID": "kaabil-test", "FCM_SERVICE_ACCOUNT_FILE": str(tmp_path / "missing.json")}
        )
        assert bad.fcm.configured
        with pytest.raises(ValueError, match="FCM service account file"):
            async with push_client(bad.fcm):
                pass

    asyncio.run(run())

"""Notifications (stored once per key) and the devices that receive push."""

from __future__ import annotations

from datetime import datetime

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from kaabil.models import Device, Notification
from kaabil.repositories.mongo import Db, new_id, to_mongo
from kaabil.shared.common import utcnow
from kaabil.shared.notifications import DevicePlatform, NotificationStatus


class NotificationRepository:
    def __init__(self, db: Db) -> None:
        self._notes = db[Notification.collection]

    async def add_once(self, notification: Notification) -> tuple[Notification, bool]:
        """Store it unless one with the same key exists. Returns the stored one and whether it is new."""
        try:
            await self._notes.insert_one(to_mongo(notification))
            return notification, True
        except DuplicateKeyError:
            raw = await self._notes.find_one({"key": notification.key})
            if raw is None:  # deleted between the two calls; never happens in normal use
                raise
            return Notification.model_validate(raw), False

    async def set_status(
        self, notification_id: str, status: NotificationStatus, *, error: str | None, now: datetime
    ) -> Notification | None:
        """Record what sending did. A notification already read stays read."""
        update: dict[str, object] = {"status": status, "error": error, "updated_at": now}
        if status == "sent":
            update["sent_at"] = now
        raw = await self._notes.find_one_and_update(
            {"_id": notification_id, "status": {"$ne": "read"}},
            {"$set": update},
            return_document=ReturnDocument.AFTER,
        )
        return Notification.model_validate(raw) if raw else None

    async def page_for(self, user_id: str, *, limit: int, before: str | None) -> list[Notification]:
        """The user's notifications, newest first; `before` is the last id of the previous page."""
        query: dict[str, object] = {"user_id": user_id}
        if before is not None:
            query["_id"] = {"$lt": before}
        cursor = self._notes.find(query).sort("_id", -1).limit(limit)
        return [Notification.model_validate(raw) async for raw in cursor]

    async def mark_read(self, user_id: str, notification_id: str) -> Notification | None:
        """Mark one of the user's notifications read; None when it is not theirs. Safe to repeat."""
        now = utcnow()
        raw = await self._notes.find_one_and_update(
            {"_id": notification_id, "user_id": user_id},
            [
                {
                    "$set": {
                        "read_at": {"$ifNull": ["$read_at", now]},
                        "sent_at": {"$ifNull": ["$sent_at", now]},
                        "status": "read",
                        "updated_at": now,
                    }
                }
            ],
            return_document=ReturnDocument.AFTER,
        )
        return Notification.model_validate(raw) if raw else None


class DeviceRepository:
    def __init__(self, db: Db) -> None:
        self._devices = db[Device.collection]

    async def register(self, user_id: str, token: str, platform: DevicePlatform) -> Device:
        """Save the token for this user. A token seen before moves to this user (same device, new login)."""
        now = utcnow()
        update = {
            "$set": {"user_id": user_id, "platform": platform, "last_seen": now, "updated_at": now},
            "$setOnInsert": {"_id": new_id(), "created_at": now},
        }
        try:
            raw = await self._devices.find_one_and_update(
                {"token": token}, update, upsert=True, return_document=ReturnDocument.AFTER
            )
        except DuplicateKeyError:  # two calls inserted the same new token at once; the other one won
            raw = await self._devices.find_one_and_update(
                {"token": token}, {"$set": update["$set"]}, return_document=ReturnDocument.AFTER
            )
        return Device.model_validate(raw)

    async def remove(self, user_id: str, token: str) -> bool:
        """Remove one of the user's tokens; False when it is not theirs."""
        result = await self._devices.delete_one({"token": token, "user_id": user_id})
        return result.deleted_count == 1

    async def forget(self, token: str) -> None:
        """Remove a token FCM no longer knows, whoever it belonged to."""
        await self._devices.delete_one({"token": token})

    async def for_user(self, user_id: str) -> list[Device]:
        cursor = self._devices.find({"user_id": user_id}).sort("last_seen", -1)
        return [Device.model_validate(raw) async for raw in cursor]

"""Notifications, stored once per key."""

from __future__ import annotations

from datetime import datetime

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from kaabil.models import Notification
from kaabil.repositories.mongo import Db, to_mongo
from kaabil.shared.common import utcnow
from kaabil.shared.notifications import NotificationStatus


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

    async def count_unread(self, user_id: str) -> int:
        return await self._notes.count_documents({"user_id": user_id, "status": {"$ne": "read"}})

    async def delete_for(self, user_id: str) -> None:
        await self._notes.delete_many({"user_id": user_id})

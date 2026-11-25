"""Teacher alerts: list a teacher's open ones, add one, close them."""

from __future__ import annotations

from pymongo import ReturnDocument

from kaabil.models import Alert
from kaabil.repositories.mongo import Db, to_mongo
from kaabil.shared.common import utcnow
from kaabil.shared.domain import AlertKind


class AlertRepository:
    def __init__(self, db: Db) -> None:
        self._alerts = db[Alert.collection]

    async def add(self, alert: Alert) -> None:
        """Safe to repeat: the same id is stored once."""
        await self._alerts.update_one({"_id": alert.id}, {"$setOnInsert": to_mongo(alert)}, upsert=True)

    async def open_for(self, teacher_id: str) -> list[Alert]:
        cursor = self._alerts.find({"teacher_id": teacher_id, "status": "open"}).sort("created_at", -1)
        return [Alert.model_validate(raw) async for raw in cursor]

    async def close(self, teacher_id: str, alert_id: str) -> Alert | None:
        """Close one of this teacher's alerts; None when it is not theirs or does not exist."""
        now = utcnow()
        raw = await self._alerts.find_one_and_update(
            {"_id": alert_id, "teacher_id": teacher_id},
            [
                {
                    "$set": {
                        "closed_at": {"$ifNull": ["$closed_at", now]},
                        "status": "done",
                        "updated_at": now,
                    }
                }
            ],
            return_document=ReturnDocument.AFTER,
        )
        return Alert.model_validate(raw) if raw else None

    async def close_ref(self, teacher_id: str, ref_id: str, kind: AlertKind) -> None:
        """Close the open alerts of this kind about one record (for example one mission photo)."""
        now = utcnow()
        await self._alerts.update_many(
            {"teacher_id": teacher_id, "ref_id": ref_id, "kind": kind, "status": "open"},
            {"$set": {"status": "done", "closed_at": now, "updated_at": now}},
        )

    async def close_kind(self, teacher_id: str, student_id: str, kind: AlertKind) -> None:
        now = utcnow()
        await self._alerts.update_many(
            {"teacher_id": teacher_id, "student_id": student_id, "kind": kind, "status": "open"},
            {"$set": {"status": "done", "closed_at": now, "updated_at": now}},
        )

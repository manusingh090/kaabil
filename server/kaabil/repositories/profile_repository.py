"""Store a student-confirmed profile once, including across retries after a process restart."""

from __future__ import annotations

from typing import Any

from pymongo import ReturnDocument

from kaabil.models import Profile
from kaabil.repositories.mongo import Db, new_id
from kaabil.shared.common import utcnow
from kaabil.shared.domain import KaabilCard, ProfileFields


class ProfileRepository:
    def __init__(self, db: Db) -> None:
        self._profiles = db[Profile.collection]

    async def get(self, student_id: str) -> Profile | None:
        raw = await self._profiles.find_one({"student_id": student_id})
        return Profile.model_validate(raw) if raw else None

    async def confirm(
        self, student_id: str, fields: ProfileFields, card: KaabilCard, message_id: str
    ) -> Profile:
        previous = await self.get(student_id)
        if previous is not None and previous.last_message_id == message_id:
            return previous
        now = utcnow()
        same_message = {"$eq": ["$last_message_id", {"$literal": message_id}]}
        changes: dict[str, Any] = {
            "_id": {"$ifNull": ["$_id", {"$literal": new_id()}]},
            "student_id": {"$literal": student_id},
            "created_at": {"$ifNull": ["$created_at", now]},
            "updated_at": now,
            "fields": {"$literal": fields.model_dump(mode="json")},
            "facts": {"$ifNull": ["$facts", []]},
            "status": "waiting_teacher",
            "card": {"$literal": card.model_dump(mode="json")},
            "verified_by": None,
            "verified_at": None,
            "teacher_note": None,
            "embedding": None,
            "version": {"$add": [{"$ifNull": ["$version", 0]}, 1]},
            "last_message_id": {"$literal": message_id},
        }
        # Another worker may have committed this message after our initial read.
        # Keep every existing field, including teacher verification, on that duplicate.
        changes = {key: {"$cond": [same_message, f"${key}", value]} for key, value in changes.items()}
        raw = await self._profiles.find_one_and_update(
            {"student_id": student_id},
            [{"$set": changes}],
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return Profile.model_validate(raw)

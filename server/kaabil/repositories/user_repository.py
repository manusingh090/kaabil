"""Users: the only code that reads or writes the `users` collection."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import datetime
from typing import Any

from pymongo import ReturnDocument

from kaabil.models import User
from kaabil.repositories.mongo import Db, to_mongo
from kaabil.shared.common import utcnow


class UserRepository:
    def __init__(self, db: Db) -> None:
        self._users = db[User.collection]

    async def get(self, user_id: str) -> User | None:
        raw = await self._users.find_one({"_id": user_id})
        return User.model_validate(raw) if raw else None

    async def many(self, user_ids: list[str]) -> list[User]:
        if not user_ids:
            return []
        return [User.model_validate(raw) async for raw in self._users.find({"_id": {"$in": user_ids}})]

    async def by_phone_hash(self, phone_hash: str) -> User | None:
        raw = await self._users.find_one({"phone_hash": phone_hash})
        return User.model_validate(raw) if raw else None

    async def insert(self, user: User) -> User:
        await self._users.insert_one(to_mongo(user))
        return user

    async def update(self, user_id: str, changes: dict[str, Any]) -> User | None:
        """Set the given fields; returns the updated user, or None when it does not exist."""
        raw = await self._users.find_one_and_update(
            {"_id": user_id},
            {"$set": {**changes, "updated_at": utcnow()}},
            return_document=ReturnDocument.AFTER,
        )
        return User.model_validate(raw) if raw else None

    async def upsert_by_phone_hash(self, user: User) -> User:
        """Create the user, or set the role, name and partner type of an existing one (for seeding)."""
        doc = to_mongo(user)
        keep = {k: doc.pop(k) for k in ("role", "name", "partner_type", "phone", "updated_at")}
        raw = await self._users.find_one_and_update(
            {"phone_hash": user.phone_hash},
            {"$set": keep, "$setOnInsert": doc},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return User.model_validate(raw)

    async def class_students_since(self, joined_before: datetime) -> AsyncIterator[User]:
        """Students in a class whose account is older than `joined_before`, oldest first."""
        cursor = self._users.find(
            {"role": "student", "class_id": {"$type": "string"}, "created_at": {"$lt": joined_before}}
        ).sort("_id", 1)
        async for raw in cursor:
            yield User.model_validate(raw)

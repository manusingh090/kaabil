"""Classes: the only code that reads or writes the `classes` collection, and who is in a class."""

from __future__ import annotations

import secrets

from pymongo.errors import DuplicateKeyError

from kaabil.models import SchoolClass, User
from kaabil.repositories.mongo import Db, new_id, to_mongo

JOIN_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I, easy to read out to a class


def new_join_code() -> str:
    return "".join(secrets.choice(JOIN_ALPHABET) for _ in range(6))


class ClassRepository:
    def __init__(self, db: Db) -> None:
        self._classes = db[SchoolClass.collection]
        self._users = db[User.collection]

    async def create(self, teacher_id: str, name: str, institution: str) -> SchoolClass:
        """A new class with a join code no other class has."""
        for _ in range(5):
            school_class = SchoolClass.model_validate(
                {
                    "_id": new_id(),
                    "teacher_id": teacher_id,
                    "name": name,
                    "institution": institution,
                    "join_code": new_join_code(),
                }
            )
            try:
                await self._classes.insert_one(to_mongo(school_class))
            except DuplicateKeyError:
                continue
            return school_class
        raise RuntimeError("Could not find a free join code")

    async def get(self, class_id: str) -> SchoolClass | None:
        raw = await self._classes.find_one({"_id": class_id})
        return SchoolClass.model_validate(raw) if raw else None

    async def by_code(self, join_code: str) -> SchoolClass | None:
        raw = await self._classes.find_one({"join_code": join_code})
        return SchoolClass.model_validate(raw) if raw else None

    async def of_teacher(self, teacher_id: str) -> list[SchoolClass]:
        cursor = self._classes.find({"teacher_id": teacher_id}).sort("created_at", 1)
        return [SchoolClass.model_validate(raw) async for raw in cursor]

    async def student_count(self, class_id: str) -> int:
        return await self._users.count_documents({"class_id": class_id, "role": "student"})

    async def students(self, class_ids: list[str]) -> list[User]:
        """Students in these classes."""
        if not class_ids:
            return []
        cursor = self._users.find({"class_id": {"$in": class_ids}, "role": "student"})
        return [User.model_validate(raw) async for raw in cursor]

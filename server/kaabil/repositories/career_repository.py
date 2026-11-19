"""The career catalogue, each student's latest plan, and their feedback on paths."""

from __future__ import annotations

from typing import Any, Literal

from pymongo import ReplaceOne, ReturnDocument

from kaabil.models import Career, CareerFeedback, CareerPlan
from kaabil.repositories.mongo import Db, new_id, to_mongo
from kaabil.shared.careers import CareerEntry, Catalogue
from kaabil.shared.common import utcnow


class CareerRepository:
    def __init__(self, db: Db) -> None:
        self._careers = db[Career.collection]
        self._plans = db[CareerPlan.collection]
        self._feedback = db[CareerFeedback.collection]

    # ------------------------------------------------------------ catalogue

    async def catalogue(self) -> list[CareerEntry]:
        """Every checked path, in a stable order."""
        return [Career.model_validate(raw).entry async for raw in self._careers.find().sort("_id", 1)]

    async def catalogue_version(self) -> int:
        raw = await self._careers.find_one({}, sort=[("catalogue_version", -1)])
        return Career.model_validate(raw).catalogue_version if raw else 0

    async def get(self, career_id: str) -> CareerEntry | None:
        raw = await self._careers.find_one({"_id": career_id})
        return Career.model_validate(raw).entry if raw else None

    async def replace_catalogue(self, catalogue: Catalogue) -> int:
        """Upsert every path and remove paths no longer in the catalogue. Returns how many are stored."""
        now = utcnow()
        ops = [
            ReplaceOne(
                {"_id": entry.id},
                # Links (HttpUrl) are stored as plain strings; "from" keeps its catalogue name.
                {
                    "_id": entry.id,
                    "entry": entry.model_dump(by_alias=True, mode="json"),
                    "catalogue_version": catalogue.version,
                    "updated_at": now,
                },
                upsert=True,
            )
            for entry in catalogue.careers
        ]
        if ops:
            await self._careers.bulk_write(ops, ordered=False)
        await self._careers.delete_many({"_id": {"$nin": [c.id for c in catalogue.careers]}})
        return await self._careers.count_documents({})

    # ------------------------------------------------------------ plans

    async def plan(self, student_id: str) -> CareerPlan | None:
        raw = await self._plans.find_one({"student_id": student_id})
        return CareerPlan.model_validate(raw) if raw else None

    async def save_plan(self, plan: CareerPlan) -> CareerPlan:
        """Replace the student's plan. Saving the same message again changes nothing (retry-safe)."""
        doc = to_mongo(plan)
        doc.pop("_id", None)
        doc.pop("created_at", None)
        raw = await self._plans.find_one_and_update(
            {"student_id": plan.student_id},
            {
                "$set": doc | {"updated_at": utcnow()},
                "$setOnInsert": {"_id": new_id(), "created_at": utcnow()},
            },
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return CareerPlan.model_validate(raw)

    # ------------------------------------------------------------ feedback

    async def feedback(self, student_id: str) -> list[CareerFeedback]:
        return [
            CareerFeedback.model_validate(raw)
            async for raw in self._feedback.find({"student_id": student_id}).sort("updated_at", 1)
        ]

    async def excluded(self, student_id: str) -> list[str]:
        return [f.career_id for f in await self.feedback(student_id) if f.verdict == "not_fit"]

    async def add_feedback(
        self,
        student_id: str,
        career_id: str,
        verdict: Literal["interested", "not_fit"],
        reason: str | None,
    ) -> CareerFeedback:
        now = utcnow()
        update: dict[str, Any] = {
            "$set": {"verdict": verdict, "reason": reason, "updated_at": now},
            "$setOnInsert": {"_id": new_id(), "created_at": now},
        }
        raw = await self._feedback.find_one_and_update(
            {"student_id": student_id, "career_id": career_id},
            update,
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return CareerFeedback.model_validate(raw)

    async def delete_student(self, student_id: str) -> None:
        """Part of deleting a profile: the plan and feedback go with it."""
        await self._plans.delete_many({"student_id": student_id})
        await self._feedback.delete_many({"student_id": student_id})

"""Mentor modules and their purchases: the only code that reads or writes `modules` and `module_purchases`."""

from __future__ import annotations

from typing import Any

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from kaabil.models import MentorModule, ModulePurchase
from kaabil.repositories.mongo import Db, to_mongo
from kaabil.shared.common import utcnow


class ModuleRepository:
    def __init__(self, db: Db) -> None:
        self._modules = db[MentorModule.collection]
        self._purchases = db[ModulePurchase.collection]

    # ------------------------------------------------------------ modules

    async def insert(self, module: MentorModule) -> MentorModule:
        doc = to_mongo(module)
        doc["lessons"] = [lesson.model_dump(mode="json") for lesson in module.lessons]  # links as text
        await self._modules.insert_one(doc)
        return module

    async def get(self, module_id: str) -> MentorModule | None:
        raw = await self._modules.find_one({"_id": module_id})
        return MentorModule.model_validate(raw) if raw else None

    async def by_ids(self, ids: list[str]) -> dict[str, MentorModule]:
        if not ids:
            return {}
        cursor = self._modules.find({"_id": {"$in": ids}})
        return {m.id: m for m in [MentorModule.model_validate(raw) async for raw in cursor]}

    async def of_mentor(self, mentor_id: str) -> list[MentorModule]:
        cursor = self._modules.find({"mentor_id": mentor_id}).sort("created_at", -1)
        return [MentorModule.model_validate(raw) async for raw in cursor]

    async def active(self, career_ids: list[str] | None = None) -> list[MentorModule]:
        query: dict[str, Any] = {"active": True}
        if career_ids:
            query["career_ids"] = {"$in": career_ids}
        cursor = self._modules.find(query).sort("created_at", -1).limit(200)
        return [MentorModule.model_validate(raw) async for raw in cursor]

    async def update(self, module_id: str, mentor_id: str, changes: dict[str, Any]) -> MentorModule | None:
        """Only the mentor who wrote it; None when it is not theirs."""
        raw = await self._modules.find_one_and_update(
            {"_id": module_id, "mentor_id": mentor_id},
            {"$set": {**changes, "updated_at": utcnow()}},
            return_document=ReturnDocument.AFTER,
        )
        return MentorModule.model_validate(raw) if raw else None

    # ------------------------------------------------------------ purchases

    async def buy(self, purchase: ModulePurchase) -> tuple[ModulePurchase, bool]:
        """Record the purchase once. Returns (stored, created): a second tap returns the first one."""
        try:
            await self._purchases.insert_one(to_mongo(purchase))
        except DuplicateKeyError:
            existing = await self.purchase(purchase.module_id, purchase.student_id)
            assert existing is not None
            return existing, False
        return purchase, True

    async def purchase(self, module_id: str, student_id: str) -> ModulePurchase | None:
        raw = await self._purchases.find_one({"module_id": module_id, "student_id": student_id})
        return ModulePurchase.model_validate(raw) if raw else None

    async def bought_by(self, student_id: str) -> list[ModulePurchase]:
        cursor = self._purchases.find({"student_id": student_id}).sort("created_at", -1)
        return [ModulePurchase.model_validate(raw) async for raw in cursor]

    async def sales_of(self, mentor_id: str) -> list[ModulePurchase]:
        cursor = self._purchases.find({"mentor_id": mentor_id}).sort("created_at", -1)
        return [ModulePurchase.model_validate(raw) async for raw in cursor]

"""Cost, payback and salary data for career routes."""

from __future__ import annotations

from pymongo import ReplaceOne

from kaabil.models import CareerMoneyAssumptions, CareerMoneyDoc
from kaabil.repositories.mongo import Db
from kaabil.shared.career_money import CareerMoney, CareerMoneyCatalogue
from kaabil.shared.common import utcnow


class CareerMoneyRepository:
    def __init__(self, db: Db) -> None:
        self._money = db[CareerMoneyDoc.collection]
        self._assumptions = db[CareerMoneyAssumptions.collection]

    async def get(self, career_id: str) -> CareerMoney | None:
        raw = await self._money.find_one({"_id": career_id})
        return CareerMoneyDoc.model_validate(raw).entry if raw else None

    async def many(self, career_ids: list[str]) -> dict[str, CareerMoney]:
        found: dict[str, CareerMoney] = {}
        async for raw in self._money.find({"_id": {"$in": career_ids}}):
            doc = CareerMoneyDoc.model_validate(raw)
            found[doc.id] = doc.entry
        return found

    async def assumptions(self) -> CareerMoneyAssumptions | None:
        raw = await self._assumptions.find_one({"_id": "current"})
        return CareerMoneyAssumptions.model_validate(raw) if raw else None

    async def replace_catalogue(self, catalogue: CareerMoneyCatalogue) -> int:
        """Upsert every path and the assumptions; remove paths no longer in the file."""
        now = utcnow()
        ops = [
            ReplaceOne(
                {"_id": entry.career_id},
                {
                    "_id": entry.career_id,
                    # Dates and links are not BSON types: entries are stored in their JSON form.
                    "entry": entry.model_dump(mode="json"),
                    "version": catalogue.version,
                    "updated_at": now,
                },
                upsert=True,
            )
            for entry in catalogue.careers
        ]
        await self._money.bulk_write(ops, ordered=False)
        await self._money.delete_many({"_id": {"$nin": [c.career_id for c in catalogue.careers]}})
        await self._assumptions.replace_one(
            {"_id": "current"},
            {
                "_id": "current",
                "assumptions": catalogue.assumptions.model_dump(mode="json"),
                "schemes": {k: v.model_dump(mode="json") for k, v in catalogue.schemes.items()},
                "version": catalogue.version,
                "updated_at": now,
            },
            upsert=True,
        )
        return await self._money.count_documents({})

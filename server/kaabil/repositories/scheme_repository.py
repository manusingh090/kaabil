"""The scheme catalogue and each student's latest eligibility check."""

from __future__ import annotations

from pymongo import ReplaceOne, ReturnDocument

from kaabil.models import EligibilityCheck, Scheme
from kaabil.repositories.mongo import Db, new_id, to_mongo
from kaabil.shared.common import utcnow
from kaabil.shared.schemes import SchemeCatalogue, SchemeEntry


class SchemeRepository:
    def __init__(self, db: Db) -> None:
        self._schemes = db[Scheme.collection]
        self._checks = db[EligibilityCheck.collection]

    # ------------------------------------------------------------ catalogue

    async def catalogue(self) -> list[SchemeEntry]:
        return [Scheme.model_validate(raw).entry async for raw in self._schemes.find().sort("_id", 1)]

    async def catalogue_version(self) -> int:
        raw = await self._schemes.find_one({}, sort=[("catalogue_version", -1)])
        return Scheme.model_validate(raw).catalogue_version if raw else 0

    async def get(self, scheme_id: str) -> SchemeEntry | None:
        raw = await self._schemes.find_one({"_id": scheme_id})
        return Scheme.model_validate(raw).entry if raw else None

    async def replace_catalogue(self, catalogue: SchemeCatalogue) -> int:
        """Upsert every scheme and remove schemes no longer in the catalogue."""
        now = utcnow()
        ops = [
            ReplaceOne(
                {"_id": entry.id},
                {
                    "_id": entry.id,
                    "entry": entry.model_dump(mode="json"),
                    "catalogue_version": catalogue.version,
                    "updated_at": now,
                },
                upsert=True,
            )
            for entry in catalogue.schemes
        ]
        if ops:
            await self._schemes.bulk_write(ops, ordered=False)
        await self._schemes.delete_many({"_id": {"$nin": [s.id for s in catalogue.schemes]}})
        return await self._schemes.count_documents({})

    # ------------------------------------------------------------ checks

    async def latest(self, student_id: str) -> EligibilityCheck | None:
        raw = await self._checks.find_one({"student_id": student_id})
        return EligibilityCheck.model_validate(raw) if raw else None

    async def save_check(self, check: EligibilityCheck) -> EligibilityCheck:
        """Replace the student's check. Saving the same message again changes nothing (retry-safe)."""
        doc = to_mongo(check)
        # Links and plain dates are not BSON types: results are stored in their JSON form.
        doc["results"] = [r.model_dump(mode="json") for r in check.results]
        doc.pop("_id", None)
        doc.pop("created_at", None)
        raw = await self._checks.find_one_and_update(
            {"student_id": check.student_id},
            {
                "$set": doc | {"updated_at": utcnow()},
                "$setOnInsert": {"_id": new_id(), "created_at": utcnow()},
            },
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return EligibilityCheck.model_validate(raw)

    async def delete_student(self, student_id: str) -> None:
        """Part of deleting a profile: the eligibility results go with it."""
        await self._checks.delete_many({"student_id": student_id})

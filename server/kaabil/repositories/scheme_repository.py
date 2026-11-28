"""The scheme catalogue and each student's latest eligibility check."""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping
from typing import Any

from pymongo import ReturnDocument, UpdateOne

from kaabil.models import EligibilityCheck, Scheme
from kaabil.repositories.mongo import Db, new_id, to_mongo
from kaabil.shared.common import utcnow
from kaabil.shared.schemes import SchemeCatalogue, SchemeEntry
from kaabil.shared.vectors import TextVector

NO_VECTOR = {"embedding": 0}


class SchemeRepository:
    def __init__(self, db: Db) -> None:
        self._schemes = db[Scheme.collection]
        self._checks = db[EligibilityCheck.collection]

    # ------------------------------------------------------------ catalogue

    async def catalogue(self) -> list[SchemeEntry]:
        cursor = self._schemes.find({}, NO_VECTOR).sort("_id", 1)
        return [Scheme.model_validate(raw).entry async for raw in cursor]

    async def catalogue_version(self) -> int:
        raw = await self._schemes.find_one({}, NO_VECTOR, sort=[("catalogue_version", -1)])
        return Scheme.model_validate(raw).catalogue_version if raw else 0

    async def get(self, scheme_id: str) -> SchemeEntry | None:
        raw = await self._schemes.find_one({"_id": scheme_id}, NO_VECTOR)
        return Scheme.model_validate(raw).entry if raw else None

    async def vector_state(self) -> dict[str, tuple[str | None, str | None]]:
        """(embedding_hash, embedding_model) of each stored scheme that has a vector, by id."""
        cursor = self._schemes.find(
            {"embedding": {"$type": "array"}}, {"embedding_hash": 1, "embedding_model": 1}
        )
        return {raw["_id"]: (raw.get("embedding_hash"), raw.get("embedding_model")) async for raw in cursor}

    async def replace_catalogue(self, catalogue: SchemeCatalogue, vectors: Mapping[str, TextVector]) -> int:
        """Upsert every scheme and remove schemes no longer in the catalogue.

        `vectors` holds a new embedding for each scheme whose text changed; one left out keeps its
        stored vector. A scheme that would end up without any vector is refused before anything is
        written."""
        stored = await self.vector_state()
        missing = [s.id for s in catalogue.schemes if s.id not in vectors and s.id not in stored]
        if missing:
            raise ValueError(f"no embedding for: {', '.join(missing)}")
        now = utcnow()
        ops = []
        for entry in catalogue.schemes:
            doc: dict[str, Any] = {
                "entry": entry.model_dump(mode="json"),
                "catalogue_version": catalogue.version,
                "active": True,
                "updated_at": now,
            }
            if entry.id in vectors:
                doc |= vectors[entry.id].fields()
            ops.append(UpdateOne({"_id": entry.id}, {"$set": doc}, upsert=True))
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

    async def checks_with(self, scheme_ids: list[str]) -> AsyncIterator[EligibilityCheck]:
        """Every student's latest check that has a result for one of these schemes (deadline alerts)."""
        cursor = self._checks.find({"results.scheme_id": {"$in": scheme_ids}}).sort("_id", 1)
        async for raw in cursor:
            yield EligibilityCheck.model_validate(raw)

    async def delete_student(self, student_id: str) -> None:
        """Part of deleting a profile: the eligibility results go with it."""
        await self._checks.delete_many({"student_id": student_id})

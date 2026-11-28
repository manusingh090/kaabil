"""The career catalogue, each student's latest plan, and their feedback on paths."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from typing import Any, Literal

from pymongo import ReturnDocument, UpdateOne

from kaabil.models import Career, CareerFeedback, CareerPlan
from kaabil.repositories.mongo import Db, new_id, to_mongo
from kaabil.shared.career_search import ScoredCareer
from kaabil.shared.careers import CareerEntry, Catalogue, EntryLevel
from kaabil.shared.common import Lang, utcnow
from kaabil.shared.vectors import TextVector

VECTOR_INDEX = "careers_embedding"
"""Defined in server/vector/careers.json."""
MAX_CANDIDATES = 10_000
"""Atlas's upper limit for numCandidates."""
NO_VECTOR = {"embedding": 0}


def levels_of(entry: CareerEntry) -> list[EntryLevel]:
    """The entry levels of a path's routes, stored as `levels` for the vector search filter."""
    return sorted({route.from_ for route in entry.routes})


class CareerRepository:
    def __init__(self, db: Db) -> None:
        self._careers = db[Career.collection]
        self._plans = db[CareerPlan.collection]
        self._feedback = db[CareerFeedback.collection]

    # ------------------------------------------------------------ catalogue

    async def all_active(self) -> list[CareerEntry]:
        """Every active path, in a stable order. Read on each use, so a re-seed shows at once."""
        cursor = self._careers.find({"active": True}, NO_VECTOR).sort("_id", 1)
        return [Career.model_validate(raw).entry async for raw in cursor]

    async def catalogue_version(self) -> int:
        raw = await self._careers.find_one({}, NO_VECTOR, sort=[("catalogue_version", -1)])
        return Career.model_validate(raw).catalogue_version if raw else 0

    async def get(self, career_id: str) -> CareerEntry | None:
        raw = await self._careers.find_one({"_id": career_id}, NO_VECTOR)
        return Career.model_validate(raw).entry if raw else None

    async def titles(self, career_ids: list[str], lang: Lang = "en") -> dict[str, str]:
        """Path titles by id in `lang` (English when the catalogue has none), for lists and chips."""
        if not career_ids:
            return {}
        cursor = self._careers.find({"_id": {"$in": career_ids}}, {"entry.title": 1})
        out = {}
        async for raw in cursor:
            title = raw.get("entry", {}).get("title", {})
            out[raw["_id"]] = title.get(lang) or title.get("en") or raw["_id"]
        return out

    async def vector_state(self) -> dict[str, tuple[str | None, str | None]]:
        """(embedding_hash, embedding_model) of each stored path that has a vector, by id."""
        cursor = self._careers.find(
            {"embedding": {"$type": "array"}}, {"embedding_hash": 1, "embedding_model": 1}
        )
        return {raw["_id"]: (raw.get("embedding_hash"), raw.get("embedding_model")) async for raw in cursor}

    async def replace_catalogue(self, catalogue: Catalogue, vectors: Mapping[str, TextVector]) -> int:
        """Upsert every path and remove paths no longer in the catalogue. Returns how many are stored.

        `vectors` holds a new embedding for each path whose text changed; a path left out keeps its
        stored one (the seed checks it is still current). A path that would end up without any vector
        is refused before anything is written, so the database never holds half a catalogue."""
        stored = await self.vector_state()
        missing = [c.id for c in catalogue.careers if c.id not in vectors and c.id not in stored]
        if missing:
            raise ValueError(f"no embedding for: {', '.join(missing)}")
        now = utcnow()
        ops = []
        for entry in catalogue.careers:
            doc: dict[str, Any] = {
                # Links (HttpUrl) are stored as plain strings; "from" keeps its catalogue name.
                "entry": entry.model_dump(by_alias=True, mode="json"),
                "catalogue_version": catalogue.version,
                "active": True,
                "levels": levels_of(entry),
                "updated_at": now,
            }
            if entry.id in vectors:
                doc |= vectors[entry.id].fields()
            ops.append(UpdateOne({"_id": entry.id}, {"$set": doc}, upsert=True))
        if ops:
            await self._careers.bulk_write(ops, ordered=False)
        await self._careers.delete_many({"_id": {"$nin": [c.id for c in catalogue.careers]}})
        return await self._careers.count_documents({})

    async def search(
        self,
        vector: Sequence[float] | None,
        levels: Sequence[EntryLevel],
        *,
        limit: int,
        exclude_ids: Collection[str] = (),
        stem: bool | None = None,
    ) -> list[ScoredCareer]:
        """Active paths closest to `vector` (cosine), best first, with their scores.

        Hard filters inside `$vectorSearch`: `active`, `levels` (some route enters at one of these
        levels) and `entry.stem` when given. Excluded ids are dropped after the search, which asks for
        that many more so `limit` still holds. Without a vector (no profile text, or embeddings off or
        down) the same filters give paths in catalogue order with score 0."""
        if limit < 1 or not levels:
            return []
        flt: dict[str, Any] = {"active": True, "levels": {"$in": list(levels)}}
        if stem is not None:
            flt["entry.stem"] = stem
        excluded = sorted(set(exclude_ids))
        if vector is None:
            query = flt | ({"_id": {"$nin": excluded}} if excluded else {})
            cursor = self._careers.find(query, NO_VECTOR).sort("_id", 1).limit(limit)
            return [ScoredCareer(Career.model_validate(raw).entry, 0.0) async for raw in cursor]
        fetch = limit + len(excluded)
        pipeline: list[dict[str, Any]] = [
            {
                "$vectorSearch": {
                    "index": VECTOR_INDEX,
                    "path": "embedding",
                    "queryVector": list(vector),
                    "numCandidates": min(MAX_CANDIDATES, max(100, fetch * 10)),
                    "limit": fetch,
                    "filter": flt,
                }
            },
            {"$project": NO_VECTOR},
            {"$set": {"_score": {"$meta": "vectorSearchScore"}}},
        ]
        if excluded:
            pipeline.append({"$match": {"_id": {"$nin": excluded}}})
        pipeline.append({"$limit": limit})
        found = []
        async for raw in await self._careers.aggregate(pipeline):
            score = float(raw.pop("_score"))
            found.append(ScoredCareer(Career.model_validate(raw).entry, score))
        return found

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

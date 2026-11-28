from datetime import timedelta
from typing import Any

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from kaabil.models.jobs import EmployerJob
from kaabil.repositories.mongo import Db, new_id, to_mongo
from kaabil.shared.common import utcnow
from kaabil.shared.geo import GeoPoint
from kaabil.shared.jobs import ConfirmedJob, JobDraft


class EmployerJobRepository:
    def __init__(self, db: Db) -> None:
        self.rows = db[EmployerJob.collection]

    async def enqueue(self, job: EmployerJob) -> None:
        try:
            await self.rows.insert_one(to_mongo(job))
        except DuplicateKeyError:
            if not await self.rows.find_one({"message_sid": job.message_sid}, {"_id": 1}):
                raise

    async def claim_next(self) -> EmployerJob | None:
        now = utcnow()
        return await self._claim(
            {"$or": [{"status": "queued"}, {"status": "processing", "lease_until": {"$lte": now}}]}
        )

    async def claim_missing_audio(self, owner: str, job_id: str) -> EmployerJob | None:
        return await self._claim(
            {"_id": job_id, "owner_id": owner, "status": "draft", "transcript": "", "note": {"$ne": ""}}
        )

    async def _claim(self, query: dict[str, Any]) -> EmployerJob | None:
        raw = await self.rows.find_one_and_update(
            query,
            {
                "$set": {
                    "status": "processing",
                    "lease_until": utcnow() + timedelta(minutes=5),
                    "claim": new_id(),
                }
            },
            sort=[("created_at", 1)],
            return_document=ReturnDocument.AFTER,
        )
        return EmployerJob.model_validate(raw) if raw else None

    async def finish(self, job: EmployerJob, details: JobDraft, transcript: str, note: str) -> None:
        await self.rows.update_one(
            {"_id": job.id, "claim": job.claim, "status": "processing"},
            {
                "$set": {
                    "status": "draft",
                    "details": details.model_dump(),
                    "note": note,
                    "transcript": transcript,
                    "updated_at": utcnow(),
                    "lease_until": None,
                    "claim": None,
                    "media_sid": None,
                    "media_url": None,
                }
            },
        )

    async def get(self, job_id: str) -> EmployerJob | None:
        raw = await self.rows.find_one({"_id": job_id})
        return EmployerJob.model_validate(raw) if raw else None

    async def list_jobs(self, query: dict[str, Any]) -> list[EmployerJob]:
        return [EmployerJob.model_validate(r) async for r in self.rows.find(query).sort("created_at", -1)]

    async def publish(self, owner: str, job_id: str, details: ConfirmedJob) -> EmployerJob | None:
        raw = await self.rows.find_one_and_update(
            {"_id": job_id, "owner_id": owner, "status": "draft"},
            {
                "$set": {
                    "status": "published",
                    "details": details.model_dump(),
                    "updated_at": utcnow(),
                    "transcript": "",
                    "note": "",
                }
            },
            return_document=ReturnDocument.AFTER,
        )
        if not raw:  # An identical confirmation can be retried after a lost response.
            raw = await self.rows.find_one(
                {"_id": job_id, "owner_id": owner, "status": "published", "details": details.model_dump()}
            )
        return EmployerJob.model_validate(raw) if raw else None

    async def close(self, owner: str, job_id: str) -> bool:
        result = await self.rows.update_one(
            {"_id": job_id, "owner_id": owner, "status": {"$in": ["draft", "published", "closed"]}},
            {"$set": {"status": "closed", "updated_at": utcnow(), "transcript": "", "note": ""}},
        )
        return result.matched_count == 1

    async def interest(self, student: str, job_id: str) -> bool:
        result = await self.rows.update_one(
            {"_id": job_id, "status": "published"},
            {"$addToSet": {"interested": student}},
        )
        return result.matched_count == 1

    async def published_near(
        self, point: GeoPoint, radius_km: float, limit: int = 60
    ) -> list[tuple[EmployerJob, float]]:
        """Published vacancies with a place on the map within the radius, nearest first, with km."""
        pipeline: list[dict[str, Any]] = [
            {
                "$geoNear": {
                    "near": point.model_dump(),
                    "distanceField": "_km",
                    "distanceMultiplier": 0.001,
                    "maxDistance": radius_km * 1000,
                    "query": {"status": "published"},
                    "spherical": True,
                }
            },
            {"$limit": limit},
        ]
        out = []
        async for raw in await self.rows.aggregate(pipeline):
            km = float(raw.pop("_km"))
            out.append((EmployerJob.model_validate(raw), km))
        return out

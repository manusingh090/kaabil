"""Background jobs: schedule, claim a due one under a lease, and record how it went.

The lease works like the chat turn lease (`chat_repository.acquire`): a job is claimed in one atomic
`find_one_and_update` only when it is due and no live lease holds it, so two workers never run it at once.
Every later write checks the lease token, so a worker whose lease ran out cannot overwrite the new holder.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from pymongo import ReturnDocument

from kaabil.models import Job
from kaabil.repositories.mongo import Db, to_mongo

ERROR_CHARS = 500


class JobRepository:
    def __init__(self, db: Db) -> None:
        self._jobs = db[Job.collection]

    async def schedule(self, job: Job) -> Job:
        """Add the job unless one with its id exists (then that one is returned unchanged).
        Safe to call at every start for a recurring job with a stable id."""
        raw = await self._jobs.find_one_and_update(
            {"_id": job.id},
            {"$setOnInsert": to_mongo(job)},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return Job.model_validate(raw)

    async def get(self, job_id: str) -> Job | None:
        raw = await self._jobs.find_one({"_id": job_id})
        return Job.model_validate(raw) if raw else None

    async def claim(self, token: str, *, now: datetime, lease_s: float) -> Job | None:
        """Take the job that has waited longest among the due ones nobody holds; None when none is due."""
        raw = await self._jobs.find_one_and_update(
            {
                "status": "pending",
                "run_at": {"$lte": now},
                "$or": [{"lease_until": None}, {"lease_until": {"$lte": now}}],
            },
            {
                "$set": {
                    "lease_token": token,
                    "lease_until": now + timedelta(seconds=lease_s),
                    "updated_at": now,
                },
                "$inc": {"attempts": 1},
            },
            sort=[("run_at", 1)],
            return_document=ReturnDocument.AFTER,
        )
        return Job.model_validate(raw) if raw else None

    async def finish(self, job: Job, *, now: datetime, next_run_at: datetime | None) -> bool:
        """The run worked. A one-off job is done; a recurring one waits for `next_run_at`.
        False when this worker no longer holds the lease (nothing is changed then)."""
        update: dict[str, object] = {
            "lease_token": None,
            "lease_until": None,
            "attempts": 0,
            "last_error": None,
            "done_at": now,
            "updated_at": now,
        }
        if next_run_at is None:
            update["status"] = "done"
        else:
            update["run_at"] = next_run_at
        return await self._release(job, update)

    async def retry(self, job: Job, error: str, *, now: datetime, run_at: datetime) -> bool:
        """The run failed; try again at `run_at`. Attempts keep counting."""
        update: dict[str, object] = {
            "lease_token": None,
            "lease_until": None,
            "last_error": error[:ERROR_CHARS],
            "run_at": run_at,
            "updated_at": now,
        }
        return await self._release(job, update)

    async def give_up(self, job: Job, error: str, *, now: datetime, next_run_at: datetime | None) -> bool:
        """The last attempt failed. A one-off job is marked failed; a recurring one starts its attempts
        again at its next turn, keeping the error so it can be seen."""
        update: dict[str, object] = {
            "lease_token": None,
            "lease_until": None,
            "last_error": error[:ERROR_CHARS],
            "updated_at": now,
        }
        if next_run_at is None:
            update["status"] = "failed"
        else:
            update["run_at"] = next_run_at
            update["attempts"] = 0
        return await self._release(job, update)

    async def _release(self, job: Job, update: dict[str, object]) -> bool:
        result = await self._jobs.update_one(
            {"_id": job.id, "lease_token": job.lease_token}, {"$set": update}
        )
        return result.matched_count == 1

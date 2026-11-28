"""Hires for employer vacancies: the only code that reads or writes `job_hires`."""

from __future__ import annotations

from typing import Any

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from kaabil.models import JobHire
from kaabil.repositories.mission_repository import SeenPhoto
from kaabil.repositories.mongo import Db, new_id, to_mongo
from kaabil.shared.common import utcnow
from kaabil.shared.jobs import HireStatus
from kaabil.shared.missions import ProofCheck, hash_bands

NO_PHOTO = {"photo_jpeg": 0}


class JobHireRepository:
    def __init__(self, db: Db) -> None:
        self._hires = db[JobHire.collection]

    @staticmethod
    def _one(raw: dict[str, Any] | None) -> JobHire | None:
        return JobHire.model_validate(raw) if raw else None

    async def interest(self, job_id: str, student_id: str, employer_id: str) -> tuple[JobHire, bool]:
        """The student's hire for this vacancy, made the first time. True when it is new."""
        hire = JobHire.model_validate(
            {"_id": new_id(), "job_id": job_id, "student_id": student_id, "employer_id": employer_id}
        )
        try:
            await self._hires.insert_one(to_mongo(hire))
        except DuplicateKeyError:
            existing = await self.of_student_job(student_id, job_id)
            assert existing is not None
            return existing, False
        return hire, True

    async def of_student_job(self, student_id: str, job_id: str) -> JobHire | None:
        return self._one(await self._hires.find_one({"job_id": job_id, "student_id": student_id}, NO_PHOTO))

    async def get(self, hire_id: str) -> JobHire | None:
        return self._one(await self._hires.find_one({"_id": hire_id}, NO_PHOTO))

    async def of_student(self, student_id: str) -> dict[str, JobHire]:
        """The student's hires by vacancy id."""
        cursor = self._hires.find({"student_id": student_id}, NO_PHOTO)
        hires = [JobHire.model_validate(raw) async for raw in cursor]
        return {h.job_id: h for h in hires}

    async def of_employer(self, employer_id: str, job_id: str | None = None) -> list[JobHire]:
        query: dict[str, Any] = {"employer_id": employer_id}
        if job_id is not None:
            query["job_id"] = job_id
        cursor = self._hires.find(query, NO_PHOTO).sort("updated_at", -1)
        return [JobHire.model_validate(raw) async for raw in cursor]

    async def confirmed_of(self, student_id: str) -> list[JobHire]:
        cursor = self._hires.find({"student_id": student_id, "status": "confirmed"}, NO_PHOTO).sort(
            "decided_at", 1
        )
        return [JobHire.model_validate(raw) async for raw in cursor]

    async def decide(self, hire_id: str, employer_id: str, status: HireStatus) -> JobHire | None:
        """Accept or decline, only while the student is waiting for an answer."""
        now = utcnow()
        changes: dict[str, Any] = {"status": status, "decided_at": now, "updated_at": now}
        if status == "accepted":
            changes["accepted_at"] = now
        raw = await self._hires.find_one_and_update(
            {"_id": hire_id, "employer_id": employer_id, "status": "interested"},
            {"$set": changes},
            projection=NO_PHOTO,
            return_document=ReturnDocument.AFTER,
        )
        return self._one(raw)

    async def submit(
        self, hire_id: str, student_id: str, photo_jpeg: bytes, photo_hash: str, check: ProofCheck
    ) -> JobHire | None:
        """Attach the proof photo and its check, then wait for the employer. Only from accepted or redo."""
        now = utcnow()
        raw = await self._hires.find_one_and_update(
            {"_id": hire_id, "student_id": student_id, "status": {"$in": ["accepted", "redo"]}},
            {
                "$set": {
                    "status": "proof_sent",
                    "photo_jpeg": photo_jpeg,
                    "photo_hash": photo_hash,
                    "photo_hash_bands": hash_bands(photo_hash),
                    "check": check.model_dump(mode="python"),
                    "submitted_at": now,
                    "updated_at": now,
                },
                "$inc": {"attempts": 1},
            },
            projection=NO_PHOTO,
            return_document=ReturnDocument.AFTER,
        )
        return self._one(raw)

    async def confirm(self, hire_id: str, employer_id: str, done: bool, note: str | None) -> JobHire | None:
        """The employer's word on the proof, only while a photo waits for it."""
        now = utcnow()
        raw = await self._hires.find_one_and_update(
            {"_id": hire_id, "employer_id": employer_id, "status": "proof_sent"},
            {
                "$set": {
                    "status": "confirmed" if done else "redo",
                    "employer_note": note,
                    "decided_at": now,
                    "updated_at": now,
                }
            },
            projection=NO_PHOTO,
            return_document=ReturnDocument.AFTER,
        )
        return self._one(raw)

    async def photo(self, hire_id: str) -> tuple[JobHire, bytes] | None:
        raw = await self._hires.find_one({"_id": hire_id})
        if not raw or not raw.get("photo_jpeg"):
            return None
        hire = JobHire.model_validate(raw)
        assert hire.photo_jpeg is not None
        return hire, hire.photo_jpeg

    async def similar_photos(self, photo_hash: str, except_hire: str) -> list[SeenPhoto]:
        """Other hires' photos sharing a hash band with this one (see MissionRepository.similar_photos)."""
        cursor = self._hires.find(
            {"photo_hash_bands": {"$in": hash_bands(photo_hash)}, "_id": {"$ne": except_hire}},
            {"student_id": 1, "job_id": 1, "photo_hash": 1},
        )
        return [
            SeenPhoto(str(raw["_id"]), str(raw["student_id"]), f"job_{raw['job_id']}", str(raw["photo_hash"]))
            async for raw in cursor
            if isinstance(raw.get("photo_hash"), str)
        ]

    async def forget_photos(self, student_id: str) -> None:
        """When a student deletes their profile, their proof photos go too."""
        await self._hires.update_many(
            {"student_id": student_id}, {"$set": {"photo_jpeg": None, "updated_at": utcnow()}}
        )

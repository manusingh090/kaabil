"""Village Missions: the only code that reads or writes `missions`, `mission_tasks` and `ledger`."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from kaabil.models import LedgerEntry, Mission, MissionTask
from kaabil.repositories.mongo import Db, new_id, to_mongo
from kaabil.shared.common import utcnow
from kaabil.shared.missions import MissionCatalogue, ProofCheck, hash_bands


@dataclass(frozen=True)
class SeenPhoto:
    """A stored photo whose hash shares a band with a new one (a candidate for "sent before")."""

    task_id: str
    student_id: str
    mission_id: str
    photo_hash: str


class MissionRepository:
    def __init__(self, db: Db) -> None:
        self._missions = db[Mission.collection]
        self._tasks = db[MissionTask.collection]
        self._ledger = db[LedgerEntry.collection]

    # ------------------------------------------------------------ catalogue

    async def replace_catalogue(self, catalogue: MissionCatalogue) -> int:
        """Load the catalogue. Missions no longer in it are switched off, not deleted: tasks point at them.
        A mission keeps the time it was first added; a new one gets now (new-mission alerts)."""
        now = utcnow()
        added = {
            raw["_id"]: raw.get("added_at")
            async for raw in self._missions.find({}, {"_id": 1, "added_at": 1})
        }
        ids = []
        for entry in catalogue.missions:
            ids.append(entry.id)
            mission = Mission.model_validate(
                {
                    "_id": entry.id,
                    "entry": entry,
                    "catalogue_version": catalogue.version,
                    "added_at": added.get(entry.id, now),
                    "updated_at": now,
                }
            )
            await self._missions.replace_one({"_id": entry.id}, to_mongo(mission), upsert=True)
        await self._missions.update_many({"_id": {"$nin": ids}}, {"$set": {"active": False}})
        return len(ids)

    async def active(self) -> list[Mission]:
        cursor = self._missions.find({"active": True}).sort("_id", 1)
        return [Mission.model_validate(raw) async for raw in cursor]

    async def added_since(self, since: datetime) -> list[Mission]:
        """Active missions first added at or after `since`."""
        cursor = self._missions.find({"active": True, "added_at": {"$gte": since}}).sort("_id", 1)
        return [Mission.model_validate(raw) async for raw in cursor]

    async def get(self, mission_id: str) -> Mission | None:
        raw = await self._missions.find_one({"_id": mission_id})
        return Mission.model_validate(raw) if raw else None

    async def by_ids(self, mission_ids: list[str]) -> dict[str, Mission]:
        cursor = self._missions.find({"_id": {"$in": mission_ids}})
        return {m.id: m for m in [Mission.model_validate(raw) async for raw in cursor]}

    # ------------------------------------------------------------ tasks

    async def accept(self, student_id: str, mission_id: str, teacher_id: str | None) -> MissionTask:
        """The student's task for this mission, made the first time. Safe to repeat."""
        task = MissionTask.model_validate(
            {"_id": new_id(), "student_id": student_id, "mission_id": mission_id, "teacher_id": teacher_id}
        )
        try:
            await self._tasks.insert_one(to_mongo(task))
        except DuplicateKeyError:
            existing = await self.task(student_id, mission_id)
            assert existing is not None
            return existing
        return task

    async def task(self, student_id: str, mission_id: str) -> MissionTask | None:
        raw = await self._tasks.find_one({"student_id": student_id, "mission_id": mission_id})
        return MissionTask.model_validate(raw) if raw else None

    async def task_by_id(self, task_id: str) -> MissionTask | None:
        raw = await self._tasks.find_one({"_id": task_id})
        return MissionTask.model_validate(raw) if raw else None

    async def tasks_of(self, student_id: str) -> list[MissionTask]:
        cursor = self._tasks.find({"student_id": student_id}, {"photo_jpeg": 0}).sort("accepted_at", -1)
        return [MissionTask.model_validate(raw) async for raw in cursor]

    async def tasks_of_many(self, student_ids: list[str]) -> list[MissionTask]:
        cursor = self._tasks.find({"student_id": {"$in": student_ids}}, {"photo_jpeg": 0})
        return [MissionTask.model_validate(raw) async for raw in cursor]

    async def similar_photos(self, photo_hash: str, except_task: str) -> list[SeenPhoto]:
        """Other tasks' photos that share at least one hash band with this one, through the band index.
        Every photo within REUSE_DISTANCE bits shares a band, so none is missed; the caller measures the
        exact distance."""
        cursor = self._tasks.find(
            {"photo_hash_bands": {"$in": hash_bands(photo_hash)}, "_id": {"$ne": except_task}},
            {"student_id": 1, "mission_id": 1, "photo_hash": 1},
        )
        return [
            SeenPhoto(str(raw["_id"]), str(raw["student_id"]), str(raw["mission_id"]), str(raw["photo_hash"]))
            async for raw in cursor
            if isinstance(raw.get("photo_hash"), str)
        ]

    async def backfill_hash_bands(self) -> int:
        """Give photos stored before the band index their bands. Safe to run at every start."""
        done = 0
        cursor = self._tasks.find(
            {"photo_hash": {"$type": "string"}, "photo_hash_bands.0": {"$exists": False}}, {"photo_hash": 1}
        )
        async for raw in cursor:
            await self._tasks.update_one(
                {"_id": raw["_id"]}, {"$set": {"photo_hash_bands": hash_bands(raw["photo_hash"])}}
            )
            done += 1
        return done

    async def submit(
        self,
        task_id: str,
        student_id: str,
        teacher_id: str,
        photo_jpeg: bytes,
        photo_hash: str,
        check: ProofCheck,
    ) -> MissionTask | None:
        """Attach the photo and its check, and wait for the teacher. Only from accepted or redo."""
        now = utcnow()
        raw = await self._tasks.find_one_and_update(
            {"_id": task_id, "student_id": student_id, "status": {"$in": ["accepted", "redo"]}},
            {
                "$set": {
                    "status": "submitted",
                    "teacher_id": teacher_id,
                    "photo_jpeg": photo_jpeg,
                    "photo_hash": photo_hash,
                    "photo_hash_bands": hash_bands(photo_hash),
                    "check": check.model_dump(mode="python"),
                    "submitted_at": now,
                    "updated_at": now,
                },
                "$inc": {"attempts": 1},
            },
            return_document=ReturnDocument.AFTER,
        )
        return MissionTask.model_validate(raw) if raw else None

    async def waiting_for(self, teacher_id: str, student_ids: list[str]) -> list[MissionTask]:
        """Photos this teacher has to sign, oldest first (only students still in their classes)."""
        cursor = self._tasks.find(
            {"teacher_id": teacher_id, "status": "submitted", "student_id": {"$in": student_ids}},
            {"photo_jpeg": 0},
        ).sort("submitted_at", 1)
        return [MissionTask.model_validate(raw) async for raw in cursor]

    async def decide(
        self, task_id: str, teacher_id: str, approve: bool, note: str | None
    ) -> MissionTask | None:
        """Approve, or ask for a new photo. Only a task that waits for this teacher."""
        now = utcnow()
        raw = await self._tasks.find_one_and_update(
            {"_id": task_id, "teacher_id": teacher_id, "status": "submitted"},
            {
                "$set": {
                    "status": "approved" if approve else "redo",
                    "teacher_note": note,
                    "decided_by": teacher_id,
                    "decided_at": now,
                    "updated_at": now,
                }
            },
            projection={"photo_jpeg": 0},
            return_document=ReturnDocument.AFTER,
        )
        return MissionTask.model_validate(raw) if raw else None

    async def approved_of(self, student_id: str) -> list[MissionTask]:
        cursor = self._tasks.find({"student_id": student_id, "status": "approved"}, {"photo_jpeg": 0}).sort(
            "decided_at", 1
        )
        return [MissionTask.model_validate(raw) async for raw in cursor]

    async def photo(self, task_id: str) -> tuple[MissionTask, bytes] | None:
        raw = await self._tasks.find_one({"_id": task_id})
        if not raw or not raw.get("photo_jpeg"):
            return None
        task = MissionTask.model_validate(raw)
        assert task.photo_jpeg is not None
        return task, task.photo_jpeg

    async def forget_photos(self, student_id: str) -> None:
        """When a student deletes their profile, their photos go too. The ledger stays for audits."""
        await self._tasks.update_many(
            {"student_id": student_id}, {"$set": {"photo_jpeg": None, "updated_at": utcnow()}}
        )

    # ------------------------------------------------------------ ledger

    async def record(self, entries: list[LedgerEntry]) -> None:
        """Write each share once (task and payee are unique), so approving twice never pays twice."""
        for entry in entries:
            doc: dict[str, Any] = to_mongo(entry)
            await self._ledger.update_one(
                {"task_id": entry.task_id, "payee": entry.payee}, {"$setOnInsert": doc}, upsert=True
            )

    async def ledger_of(self, payee_id: str) -> list[LedgerEntry]:
        cursor = self._ledger.find({"payee_id": payee_id}).sort("created_at", -1)
        return [LedgerEntry.model_validate(raw) async for raw in cursor]

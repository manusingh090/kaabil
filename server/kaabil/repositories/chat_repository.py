"""Conversation ownership, MongoDB leases, cached replies and teacher alerts."""

from __future__ import annotations

from datetime import timedelta

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from kaabil.models import Alert, Message, SchoolClass, Thread
from kaabil.repositories.checkpoints import CHECKPOINT_COLLECTION, WRITES_COLLECTION
from kaabil.repositories.mongo import Db, to_mongo
from kaabil.shared.common import Workflow, utcnow


class ChatRepository:
    def __init__(self, db: Db) -> None:
        self._db = db
        self._threads = db[Thread.collection]
        self._messages = db[Message.collection]

    async def message(self, message_id: str) -> Message | None:
        raw = await self._messages.find_one({"_id": message_id})
        return Message.model_validate(raw) if raw else None

    async def thread(self, thread_id: str) -> Thread | None:
        raw = await self._threads.find_one({"_id": thread_id})
        return Thread.model_validate(raw) if raw else None

    async def start(self, thread: Thread) -> Thread:
        raw = await self._threads.find_one_and_update(
            {"_id": thread.id},
            {"$setOnInsert": to_mongo(thread)},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return Thread.model_validate(raw)

    async def acquire(self, thread_id: str, student_id: str, token: str, seconds: float) -> bool:
        now = utcnow()
        raw = await self._threads.find_one_and_update(
            {
                "_id": thread_id,
                "student_id": student_id,
                "closed": False,
                "$or": [{"lease_token": None}, {"lease_until": {"$lte": now}}],
            },
            {"$set": {"lease_token": token, "lease_until": now + timedelta(seconds=seconds)}},
            return_document=ReturnDocument.AFTER,
        )
        return raw is not None

    async def release(self, thread_id: str, token: str) -> None:
        await self._threads.update_one(
            {"_id": thread_id, "lease_token": token}, {"$set": {"lease_token": None, "lease_until": None}}
        )

    async def finish(
        self, thread_id: str, token: str, active_agent: Workflow | None, *, closed: bool
    ) -> bool:
        result = await self._threads.update_one(
            {"_id": thread_id, "lease_token": token},
            {"$set": {"active_agent": active_agent, "closed": closed, "updated_at": utcnow()}},
        )
        return result.matched_count == 1

    async def store(self, message: Message) -> Message:
        try:
            await self._messages.insert_one(to_mongo(message))
        except DuplicateKeyError:
            existing = await self.message(message.id)
            if existing is None:
                raise
            return existing
        return message

    async def teacher_id(self, class_id: str | None) -> str | None:
        if not class_id:
            return None
        raw = await self._db[SchoolClass.collection].find_one({"_id": class_id})
        if raw is None:
            return None
        school_class = SchoolClass.model_validate(raw)
        return school_class.teacher_id

    async def notify_teacher(self, notice: Alert) -> None:
        await self._db[Alert.collection].update_one(
            {"_id": notice.id}, {"$setOnInsert": to_mongo(notice)}, upsert=True
        )

    async def busy(self, student_id: str) -> bool:
        """True while one of the student's messages is still being processed."""
        found = await self._threads.find_one({"student_id": student_id, "lease_until": {"$gt": utcnow()}})
        return found is not None

    async def forget_student(self, student_id: str) -> int:
        """Delete the student's conversations: threads, messages (with audio) and saved graph state.

        Distress alerts are kept for the teacher; pending profile-check alerts are removed.
        Returns how many threads were deleted.
        """
        thread_ids = [str(t) for t in await self._threads.distinct("_id", {"student_id": student_id})]
        if thread_ids:
            for name in (CHECKPOINT_COLLECTION, WRITES_COLLECTION):
                await self._db[name].delete_many({"thread_id": {"$in": thread_ids}})
        await self._messages.delete_many({"student_id": student_id})
        await self._threads.delete_many({"student_id": student_id})
        await self._db[Alert.collection].delete_many({"student_id": student_id, "kind": "profile_to_verify"})
        return len(thread_ids)

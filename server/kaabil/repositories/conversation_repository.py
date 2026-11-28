"""Mentor chats: group and one-to-one conversations, their messages, and who read what."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from kaabil.models import ChatMessage, Conversation, ConversationRead
from kaabil.repositories.mongo import Db, new_id, to_mongo
from kaabil.shared.common import utcnow


class ConversationRepository:
    def __init__(self, db: Db) -> None:
        self._conversations = db[Conversation.collection]
        self._messages = db[ChatMessage.collection]
        self._reads = db[ConversationRead.collection]

    async def insert(self, conversation: Conversation) -> Conversation:
        await self._conversations.insert_one(to_mongo(conversation))
        return conversation

    async def get(self, conversation_id: str) -> Conversation | None:
        raw = await self._conversations.find_one({"_id": conversation_id})
        return Conversation.model_validate(raw) if raw else None

    async def direct(self, mentor_id: str, student_id: str) -> Conversation:
        """The one-to-one chat between a mentor and a student, made the first time (safe under races)."""
        pair = f"{mentor_id}:{student_id}"
        raw = await self._conversations.find_one({"pair": pair})
        if raw:
            return Conversation.model_validate(raw)
        conversation = Conversation(id=new_id(), kind="direct", member_ids=[mentor_id, student_id], pair=pair)
        try:
            return await self.insert(conversation)
        except DuplicateKeyError:
            raw = await self._conversations.find_one({"pair": pair})
            assert raw is not None
            return Conversation.model_validate(raw)

    async def has_direct(self, mentor_id: str, student_id: str) -> bool:
        return (
            await self._conversations.find_one({"pair": f"{mentor_id}:{student_id}"}, {"_id": 1}) is not None
        )

    async def direct_students(self, mentor_id: str) -> list[str]:
        """Students this mentor has a one-to-one chat with."""
        cursor = self._conversations.find(
            {"kind": "direct", "pair": {"$regex": f"^{mentor_id}:"}}, {"pair": 1}
        )
        return [raw["pair"].split(":", 1)[1] async for raw in cursor]

    async def for_member(self, user_id: str) -> list[Conversation]:
        cursor = self._conversations.find({"member_ids": user_id}).sort("last_message_at", -1)
        return [Conversation.model_validate(r) async for r in cursor]

    async def add_member(self, conversation_id: str, user_id: str) -> None:
        await self._conversations.update_one(
            {"_id": conversation_id}, {"$addToSet": {"member_ids": user_id}, "$set": {"updated_at": utcnow()}}
        )

    async def remove_member(self, conversation_id: str, user_id: str) -> None:
        await self._conversations.update_one(
            {"_id": conversation_id}, {"$pull": {"member_ids": user_id}, "$set": {"updated_at": utcnow()}}
        )

    # ------------------------------------------------------------ messages

    async def add_message(self, message: ChatMessage) -> ChatMessage:
        await self._messages.insert_one(to_mongo(message))
        preview = (message.text or "voice note")[:200]
        await self._conversations.update_one(
            {"_id": message.conversation_id},
            {"$set": {"last_message_at": message.created_at, "last_text": preview, "updated_at": utcnow()}},
        )
        return message

    async def message(self, message_id: str) -> ChatMessage | None:
        raw = await self._messages.find_one({"_id": message_id})
        return ChatMessage.model_validate(raw) if raw else None

    async def messages(
        self, conversation_id: str, after: datetime | None = None, limit: int = 200
    ) -> list[ChatMessage]:
        """Oldest first. With `after`, only newer messages (the app polls with the last time it has)."""
        query: dict[str, Any] = {"conversation_id": conversation_id}
        if after is not None:
            query["created_at"] = {"$gt": after}
            cursor = self._messages.find(query).sort("created_at", 1).limit(limit)
            return [ChatMessage.model_validate(r) async for r in cursor]
        cursor = self._messages.find(query).sort("created_at", -1).limit(limit)
        return list(reversed([ChatMessage.model_validate(r) async for r in cursor]))

    async def unread(self, conversation_id: str, user_id: str) -> int:
        read = await self._reads.find_one({"conversation_id": conversation_id, "user_id": user_id})
        query: dict[str, Any] = {"conversation_id": conversation_id, "sender_id": {"$ne": user_id}}
        if read:
            query["created_at"] = {"$gt": read["last_read_at"]}
        return await self._messages.count_documents(query)

    async def last_read(self, conversation_id: str, user_id: str) -> datetime | None:
        raw = await self._reads.find_one({"conversation_id": conversation_id, "user_id": user_id})
        return raw["last_read_at"] if raw else None

    async def mark_read(self, conversation_id: str, user_id: str, at: datetime) -> None:
        now = utcnow()
        await self._reads.find_one_and_update(
            {"conversation_id": conversation_id, "user_id": user_id},
            {
                "$max": {"last_read_at": at},
                "$set": {"updated_at": now},
                "$setOnInsert": {"_id": new_id(), "created_at": now},
            },
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )

    async def delete_member_data(self, user_id: str) -> None:
        """Part of deleting a profile: the person's direct chats, messages and read marks."""
        directs = [
            c["_id"] async for c in self._conversations.find({"kind": "direct", "member_ids": user_id})
        ]
        await self._messages.delete_many(
            {"$or": [{"conversation_id": {"$in": directs}}, {"sender_id": user_id}]}
        )
        await self._conversations.delete_many({"_id": {"$in": directs}})
        await self._conversations.update_many({"member_ids": user_id}, {"$pull": {"member_ids": user_id}})
        await self._reads.delete_many({"user_id": user_id})

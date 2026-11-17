"""Student profiles and conversations.

LangGraph's own checkpoint collections (from langgraph-checkpoint-mongodb) are managed by that
library and are not defined here. `threads` and `messages` are our own records next to them.
"""

from __future__ import annotations

from datetime import datetime
from typing import ClassVar, Literal

from pydantic import Field, field_validator

from kaabil.schemas.common import ClientId, Lang, ObjectIdStr, Workflow
from kaabil.schemas.db.base import Document, Embedding, Index, UserDoc
from kaabil.schemas.domain import Fact, KaabilCard, ProfileFields, ProfileStatus


class Profile(UserDoc):
    """One per student. The student can see, edit or delete it."""

    collection: ClassVar[str] = "profiles"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="student_unique", keys=(("student_id", 1),), unique=True),
        Index(name="status", keys=(("status", 1),)),
    )

    student_id: ObjectIdStr
    fields: ProfileFields = Field(default_factory=ProfileFields)
    facts: list[Fact] = Field(default_factory=list, description="At most one entry per key")
    status: ProfileStatus = "draft"
    card: KaabilCard | None = None
    verified_by: ObjectIdStr | None = None
    verified_at: datetime | None = None
    teacher_note: str | None = Field(None, max_length=300, description="Why the teacher asked for changes")
    embedding: Embedding | None = Field(
        None, description="BGE-M3 of the profile text, computed on save; used as the query for career search"
    )
    version: int = Field(1, ge=1)

    @field_validator("facts")
    @classmethod
    def _one_fact_per_key(cls, facts: list[Fact]) -> list[Fact]:
        keys = [f.key for f in facts]
        if len(keys) != len(set(keys)):
            raise ValueError("each fact key may appear only once")
        return facts


class Thread(UserDoc):
    """One conversation. Its id is the LangGraph `thread_id`."""

    collection: ClassVar[str] = "threads"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="student_recent", keys=(("student_id", 1), ("updated_at", -1))),
    )

    student_id: ObjectIdStr
    lang: Lang
    active_agent: Workflow | None = None
    closed: bool = False


class Message(Document):
    """One student message and the reply it got.

    `_id` is the `message_id` made on the phone, so when the offline queue sends the same answer
    twice the backend finds it and returns the stored reply instead of running the graph again.
    Text is stored after personal details are hidden (Presidio).
    """

    collection: ClassVar[str] = "messages"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="thread_order", keys=(("thread_id", 1), ("created_at", 1))),
    )

    id: ClientId = Field(alias="_id")
    thread_id: ObjectIdStr
    student_id: ObjectIdStr
    lang: Lang
    input_kind: Literal["start", "audio", "text", "button"]
    input_audio_key: str | None = None
    input_text: str | None = Field(None, max_length=4000, description="In the student's language")
    input_text_en: str | None = Field(None, max_length=4000, description="After translation")
    agent: Workflow | Literal["guide", "alert"]
    stage: str = Field(max_length=32)
    reply_text: str = Field(max_length=4000, description="In the student's language")
    reply_text_en: str = Field(max_length=4000)
    reply_audio_key: str | None = None
    answer_log_id: ObjectIdStr | None = Field(None, description="The AI answer record behind this reply")
    created_at: datetime

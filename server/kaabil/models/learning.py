"""Student profiles and conversations.

LangGraph's own checkpoint collections (from langgraph-checkpoint-mongodb) are managed by that
library and are not defined here. `threads` and `messages` are our own records next to them.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, ClassVar, Literal

from pydantic import Field, field_validator, model_validator

from kaabil.models.base import Document, Embedding, Index, UserDoc
from kaabil.shared.common import ClientId, Lang, ObjectIdStr, Workflow
from kaabil.shared.domain import (
    LEGACY_PROFILE_STATUS,
    CardText,
    Fact,
    KaabilCard,
    ProfileFields,
    ProfileStatus,
)


class Profile(UserDoc):
    """One per student. The student can see, edit or delete it."""

    collection: ClassVar[str] = "profiles"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="student_unique", keys=(("student_id", 1),), unique=True),
        Index(name="status", keys=(("status", 1),)),
        Index(
            name="share_code_unique",
            keys=(("card.share_code", 1),),
            unique=True,
            partial_filter={"card.share_code": {"$type": "string"}},
        ),
    )

    student_id: ObjectIdStr
    fields: ProfileFields = Field(default_factory=ProfileFields)
    facts: list[Fact] = Field(default_factory=list, description="At most one entry per key")
    status: ProfileStatus = "draft"
    card: KaabilCard | None = None
    card_text: dict[Lang, CardText] = Field(
        default_factory=dict, description="The card translated into Hindi or Marathi, saved when first shown"
    )
    embedding: Embedding | None = Field(
        None,
        description="BGE-M3 of interests, skills, goals and daily life; made on save or edit, or by Plan my "
        "path when missing or stale",
    )
    embedding_model: str | None = Field(None, max_length=100, description="Model that made `embedding`")
    embedding_hash: str | None = Field(
        None, pattern=r"^[0-9a-f]{64}$", description="text_hash of the embedded text; redo when it changes"
    )
    version: int = Field(1, ge=1)
    last_message_id: ClientId | None = Field(None, description="Makes confirmation retry-safe")

    @model_validator(mode="before")
    @classmethod
    def _drop_teacher_check(cls, data: Any) -> Any:
        # Profiles saved before 2026-11-28 carry a teacher's check; profiles are no longer checked.
        if not isinstance(data, dict):
            return data
        data = {k: v for k, v in data.items() if k not in ("verified_by", "verified_at", "teacher_note")}
        if data.get("status") in LEGACY_PROFILE_STATUS:
            data["status"] = "saved"
        return data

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
    lease_token: str | None = None
    lease_until: datetime | None = None


class Message(Document):
    """One student message and the reply it got.

    `_id` is the `message_id` made on the phone, so when the offline queue sends the same answer
    twice the backend finds it and returns the stored reply instead of running the graph again.
    Text is stored after the prototype's deterministic redactions. General Presidio support is planned.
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
    reply_text: str = Field(max_length=8000, description="In the student's language")
    reply_text_en: str = Field(max_length=4000)
    reply_audio_key: str | None = None
    reply_audio_wav: bytes | None = Field(
        None, description="Prototype audio, served only through a signed link"
    )
    request_hash: str | None = None
    response: dict[str, Any] | None = Field(None, description="Complete reply, for offline-queue retries")
    created_at: datetime

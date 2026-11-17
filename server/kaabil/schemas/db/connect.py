"""Door Openers: opportunities from partners, and masked, teacher-copied chats."""

from __future__ import annotations

from datetime import datetime
from typing import ClassVar, Literal

from pydantic import Field

from kaabil.schemas.common import Model, ObjectIdStr, Place, RupeeRange, Slug
from kaabil.schemas.db.base import Index, UserDoc

OpportunityKind = Literal["apprenticeship", "job", "internship"]


class Opportunity(UserDoc):
    collection: ClassVar[str] = "opportunities"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="open_district_kind", keys=(("status", 1), ("place.district", 1), ("kind", 1))),
        Index(name="posted_by", keys=(("posted_by", 1),)),
    )

    kind: OpportunityKind
    title: str = Field(max_length=120)
    description: str = Field(max_length=1500)
    posted_by: ObjectIdStr = Field(description="Partner (employer, NGO...) or a verified mentor")
    career_ids: list[Slug] = Field(default_factory=list)
    place: Place
    stipend: RupeeRange | None = None
    who_can_apply: str = Field(max_length=300)
    closes_on: datetime | None = None
    status: Literal["open", "closed"] = "open"


class Chat(UserDoc):
    """A student talking to a mentor or partner. The student's teacher is always copied."""

    collection: ClassVar[str] = "chats"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="pair_unique", keys=(("student_id", 1), ("other_id", 1)), unique=True),
        Index(name="other", keys=(("other_id", 1),)),
        Index(name="teacher", keys=(("teacher_id", 1),)),
    )

    student_id: ObjectIdStr
    other_id: ObjectIdStr
    teacher_id: ObjectIdStr
    opportunity_id: ObjectIdStr | None = None
    status: Literal["open", "blocked", "closed"] = "open"
    blocked_by: ObjectIdStr | None = None


class ChatReport(Model):
    reported_by: ObjectIdStr
    reason: str = Field(max_length=300)
    at: datetime


class ChatMessage(UserDoc):
    """Phone numbers and other personal details are masked before saving."""

    collection: ClassVar[str] = "chat_messages"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="chat_order", keys=(("chat_id", 1), ("created_at", 1))),
    )

    chat_id: ObjectIdStr
    sender_id: ObjectIdStr
    text: str = Field(min_length=1, max_length=2000)
    masked: bool = Field(False, description="True when something was hidden from the text")
    report: ChatReport | None = None

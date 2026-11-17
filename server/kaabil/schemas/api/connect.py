"""Door Openers: matches, opportunities and masked, teacher-copied chats."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from kaabil.schemas.common import Model, ObjectIdStr, Place, RupeeRange, Slug
from kaabil.schemas.db.connect import OpportunityKind


class MentorOut(Model):
    """Verified mentors only. No phone number, ever."""

    id: ObjectIdStr
    name: str
    headline: str
    offers: list[Literal["advice", "apprenticeship", "job"]]
    place: Place


class OpportunityOut(Model):
    id: ObjectIdStr
    kind: OpportunityKind
    title: str
    description: str
    place: Place
    stipend: RupeeRange | None
    who_can_apply: str
    closes_on: datetime | None


class OpportunityIn(Model):
    kind: OpportunityKind
    title: str = Field(max_length=120)
    description: str = Field(max_length=1500)
    career_ids: list[Slug] = Field(default_factory=list)
    place: Place
    stipend: RupeeRange | None = None
    who_can_apply: str = Field(max_length=300)
    closes_on: datetime | None = None


class MatchesOut(Model):
    mentors: list[MentorOut]
    opportunities: list[OpportunityOut]


class ChatStartIn(Model):
    other_id: ObjectIdStr = Field(description="A verified mentor or the partner behind an opportunity")
    opportunity_id: ObjectIdStr | None = None


class ChatOut(Model):
    id: ObjectIdStr
    other_name: str
    teacher_copied: Literal[True] = True
    status: Literal["open", "blocked", "closed"]
    last_message_at: datetime | None


class ChatMessageIn(Model):
    text: str = Field(min_length=1, max_length=2000)


class ChatMessageOut(Model):
    id: ObjectIdStr
    sender: Literal["student", "other", "teacher"]
    text: str = Field(description="Phone numbers and personal details masked")
    at: datetime


class ReportIn(Model):
    reason: str = Field(min_length=1, max_length=300)

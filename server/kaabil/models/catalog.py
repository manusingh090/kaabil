"""Plan my path: the career catalogue, each student's latest plan, and their feedback on paths."""

from __future__ import annotations

from datetime import datetime
from typing import ClassVar, Literal

from pydantic import Field

from kaabil.models.base import Document, Index, UserDoc
from kaabil.shared.careers import CareerEntry
from kaabil.shared.common import ClientId, Lang, ObjectIdStr, Slug, utcnow
from kaabil.shared.domain import CareerCard, RuledOut


class Career(Document):
    """One checked career path. `_id` is the slug; `entry` is validated against the catalogue model.

    Written only by `scripts/seed_careers.py` (and later the Data Updater, after a person approves).
    """

    collection: ClassVar[str] = "careers"
    indexes: ClassVar[tuple[Index, ...]] = (Index(name="sector", keys=(("entry.sector", 1),)),)

    id: Slug = Field(alias="_id")
    entry: CareerEntry
    catalogue_version: int = Field(ge=1)
    updated_at: datetime = Field(default_factory=utcnow)


class CareerPlan(UserDoc):
    """The student's latest Plan my path result. One per student; a new run replaces it."""

    collection: ClassVar[str] = "career_plans"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="student_unique", keys=(("student_id", 1),), unique=True),
    )

    student_id: ObjectIdStr
    thread_id: ObjectIdStr
    message_id: ClientId
    lang: Lang
    cards: list[CareerCard]
    ruled_out: list[RuledOut] = Field(default_factory=list)
    summary: str = Field(max_length=1000, description="English; spoken to the student after translation")
    profile_read: str = Field("", max_length=400, description="What drove the choices, for teachers")
    excluded: list[Slug] = Field(default_factory=list, description="Paths the student said do not fit")
    catalogue_version: int = Field(ge=1)


class CareerFeedback(UserDoc):
    """The student's latest verdict on one path. `not_fit` paths are left out of the next plan."""

    collection: ClassVar[str] = "career_feedback"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="student_career_unique", keys=(("student_id", 1), ("career_id", 1)), unique=True),
    )

    student_id: ObjectIdStr
    career_id: Slug
    verdict: Literal["interested", "not_fit"]
    reason: str | None = Field(None, max_length=300)

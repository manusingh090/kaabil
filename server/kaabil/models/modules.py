"""Mentor modules (short courses) and who bought them."""

from __future__ import annotations

from typing import ClassVar

from pydantic import Field

from kaabil.models.base import Index, UserDoc
from kaabil.shared.common import Lang, ObjectIdStr, Rupees, Slug
from kaabil.shared.modules import MAX_MODULE_PRICE, Lesson, PurchaseStatus


class MentorModule(UserDoc):
    """A module a mentor sells. Switched off (`active` false) it is hidden from new buyers, never from
    students who already bought it."""

    collection: ClassVar[str] = "modules"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="mentor_recent", keys=(("mentor_id", 1), ("created_at", -1))),
        Index(name="active_careers", keys=(("active", 1), ("career_ids", 1))),
    )

    mentor_id: ObjectIdStr
    title: str = Field(min_length=3, max_length=120)
    about: str = Field("", max_length=600)
    career_ids: list[Slug] = Field(default_factory=list, max_length=10, description="Paths it helps with")
    lang: Lang = Field("hi", description="The language the mentor wrote it in")
    price: Rupees = Field(0, le=MAX_MODULE_PRICE, description="0 means free")
    lessons: list[Lesson] = Field(min_length=1, max_length=20)
    active: bool = True


class ModulePurchase(UserDoc):
    """One student's purchase of one module, with where the money goes. Written once per student and
    module, so a retried tap never charges twice. Kept when the student deletes their profile, like the
    mission ledger, for audits."""

    collection: ClassVar[str] = "module_purchases"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="module_student_unique", keys=(("module_id", 1), ("student_id", 1)), unique=True),
        Index(name="mentor_recent", keys=(("mentor_id", 1), ("created_at", -1))),
        Index(name="student_recent", keys=(("student_id", 1), ("created_at", -1))),
    )

    module_id: ObjectIdStr
    student_id: ObjectIdStr
    mentor_id: ObjectIdStr
    price: Rupees
    mentor_rupees: Rupees
    kaabil_rupees: Rupees
    status: PurchaseStatus = "simulated"

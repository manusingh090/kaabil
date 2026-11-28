"""Mentor modules: what the mentor writes and sees (sales, earnings) and what a student browses and buys."""

from __future__ import annotations

from datetime import datetime

from pydantic import Field

from kaabil.dto.mentors import MentorBrief
from kaabil.shared.common import Lang, Model, ObjectIdStr, Rupees, Slug
from kaabil.shared.modules import MAX_MODULE_PRICE, Lesson, PurchaseStatus


class ModuleIn(Model):
    title: str = Field(min_length=3, max_length=120)
    about: str = Field("", max_length=600)
    career_ids: list[Slug] = Field(default_factory=list, max_length=10)
    lang: Lang = "hi"
    price: Rupees = Field(0, le=MAX_MODULE_PRICE, description="Rupees; 0 means free")
    lessons: list[Lesson] = Field(min_length=1, max_length=20)


class ModulePatch(Model):
    """Change any part; `active: false` stops new sales (buyers keep their lessons)."""

    title: str | None = Field(None, min_length=3, max_length=120)
    about: str | None = Field(None, max_length=600)
    career_ids: list[Slug] | None = Field(None, max_length=10)
    lang: Lang | None = None
    price: Rupees | None = Field(None, le=MAX_MODULE_PRICE)
    lessons: list[Lesson] | None = Field(None, min_length=1, max_length=20)
    active: bool | None = None


class LessonOut(Model):
    title: str
    body: str | None = Field(None, description="None until the student has the module")
    link: str | None = None


class ModuleOut(Model):
    """A module as a student sees it. Lesson bodies only once they have it (bought, or free)."""

    id: ObjectIdStr
    title: str
    about: str
    career_ids: list[Slug]
    career_titles: list[str]
    lang: Lang
    price: Rupees
    mentor: MentorBrief | None
    lesson_count: int
    lessons: list[LessonOut]
    owned: bool = Field(description="The student has it: bought, or free and opened")
    active: bool
    fits_your_plan: bool = Field(False, description="It helps with a path in the student's plan")


class MentorModuleOut(ModuleOut):
    """The mentor's own module, with its sales. Lessons always in full."""

    sales: int = 0
    earned: Rupees = Field(0, description="The mentor's share of all sales (simulated payments)")


class SaleOut(Model):
    module_id: ObjectIdStr
    module_title: str
    student_name: str
    price: Rupees
    mentor_rupees: Rupees
    status: PurchaseStatus
    created_at: datetime


class MentorModulesOut(Model):
    modules: list[MentorModuleOut]
    sales: list[SaleOut] = Field(description="Newest first")
    earned: Rupees = Field(description="The mentor's share of every sale (simulated: nothing is paid yet)")
    kaabil_share_percent: int


class PurchaseOut(Model):
    module: ModuleOut
    price: Rupees
    status: PurchaseStatus
    note: str = Field(description="What happened, in plain words")

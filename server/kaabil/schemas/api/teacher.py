"""Teacher view: the class, verifying profiles, checks, alerts, own modules."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from kaabil.schemas.common import EligibilityStatus, Model, ObjectIdStr, Rupees
from kaabil.schemas.db.teaching import AlertKind, Lesson
from kaabil.schemas.domain import CriterionResult, ProfileFields, ProfileStatus


class ClassIn(Model):
    name: str = Field(max_length=80)
    institution: str = Field(max_length=120)


class ClassOut(Model):
    id: ObjectIdStr
    name: str
    institution: str
    join_code: str
    student_count: int


class StudentRow(Model):
    student_id: ObjectIdStr
    name: str
    profile_status: ProfileStatus | None
    missions_pending: int
    open_alerts: int


class ClassViewOut(Model):
    class_: ClassOut = Field(alias="class")
    students: list[StudentRow]
    summary: str | None = Field(None, description="Teacher Helper's suggestion; the teacher decides")


class ProfileReviewOut(Model):
    student_id: ObjectIdStr
    name: str
    fields: ProfileFields
    status: ProfileStatus


class ProfileVerifyIn(Model):
    decision: Literal["verify", "request_changes"]
    note: str | None = Field(None, max_length=300)


class CheckReviewOut(Model):
    """An eligibility check where the AI and the rules disagreed."""

    id: ObjectIdStr
    student_id: ObjectIdStr
    student_name: str
    scheme_name: str
    criteria: list[CriterionResult]
    created_at: datetime


class CheckDecideIn(Model):
    status: EligibilityStatus
    note: str | None = Field(None, max_length=300)


class AlertOut(Model):
    id: ObjectIdStr
    kind: AlertKind
    student_id: ObjectIdStr
    student_name: str
    detail: str
    created_at: datetime


class ModuleIn(Model):
    title: str = Field(max_length=120)
    summary: str = Field(max_length=600)
    lessons: list[Lesson] = Field(default_factory=list)
    price: Rupees = 0


class ModuleOut(Model):
    id: ObjectIdStr
    teacher_name: str
    title: str
    summary: str
    lessons: list[Lesson] = Field(description="Empty until bought, unless free")
    price: Rupees
    status: Literal["draft", "published", "withdrawn"]

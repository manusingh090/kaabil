"""Teacher view of the student profile: the class, verifying profiles, alerts."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from kaabil.shared.common import EligibilityStatus, Model, ObjectIdStr
from kaabil.shared.domain import AlertKind, Fit, KaabilCard, ProfileFields, Studies


class ClassIn(Model):
    name: str = Field(max_length=80)
    institution: str = Field(max_length=120)


class ClassOut(Model):
    id: ObjectIdStr
    name: str
    institution: str
    join_code: str = Field(description="Students join the class with this code")
    student_count: int


class AlertOut(Model):
    id: ObjectIdStr
    kind: AlertKind
    student_id: ObjectIdStr
    student_name: str
    detail: str
    created_at: datetime


KnowMeStatus = Literal["not_started", "draft", "saved"]
"""Where the student is with Know me: not_started has no saved profile yet."""


class MoneyCounts(Model):
    eligible: int = 0
    not_sure: int = 0
    not_eligible: int = 0


class StudentOut(Model):
    """One student in the teacher's classes: where they are with Know me, Plan my path and Find money.
    Never private answers (income, gender): only class or course and place, and statuses."""

    student_id: ObjectIdStr
    name: str
    phone_last4: str
    class_id: ObjectIdStr
    class_name: str
    studies: Studies
    studies_label: str | None = Field(None, examples=["B.Com, year 2"])
    place: str | None = Field(None, examples=["Satara, Maharashtra"])
    know_me: KnowMeStatus
    path_count: int = Field(0, description="Paths in the latest Plan my path; 0 before the first plan")
    top_paths: list[str] = Field(default_factory=list, max_length=3, description="First path titles")
    money: MoneyCounts | None = Field(None, description="Latest Find money check; None before the first")
    open_alerts: int = 0
    signed_up_at: datetime


class PathBrief(Model):
    career_id: str
    title: str
    fit: Fit


class SchemeBrief(Model):
    """A scholarship's status only: the reasons can reveal private answers, so they stay with the student."""

    scheme_id: str
    short_name: str
    status: EligibilityStatus
    needs_teacher_check: bool = False


class StudentDetailOut(StudentOut):
    fields: ProfileFields | None = Field(None, description="The five Know me fields; None before Know me")
    card: KaabilCard | None = None
    paths: list[PathBrief] = Field(default_factory=list)
    plan_made_at: datetime | None = None
    schemes: list[SchemeBrief] = Field(default_factory=list)
    money_checked_at: datetime | None = None
    alerts: list[AlertOut] = Field(default_factory=list, description="Open alerts about this student")

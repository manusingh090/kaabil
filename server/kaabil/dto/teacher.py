"""Teacher view of the student profile: the class, verifying profiles, alerts."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from kaabil.shared.common import Model, ObjectIdStr
from kaabil.shared.domain import AlertKind, KaabilCard, ProfileFields, ProfileStatus, Studies


class ClassIn(Model):
    name: str = Field(max_length=80)
    institution: str = Field(max_length=120)


class ClassOut(Model):
    id: ObjectIdStr
    name: str
    institution: str
    join_code: str = Field(description="Students join the class with this code")
    student_count: int


class ProfileReviewOut(Model):
    """A student's profile as their teacher sees it, to verify or send back."""

    student_id: ObjectIdStr
    name: str
    class_name: str
    fields: ProfileFields
    studies: Studies = Field(description="Class or course and place, from the confirmed facts")
    status: ProfileStatus
    card: KaabilCard | None
    teacher_note: str | None = None
    verified_at: datetime | None = None
    updated_at: datetime


class ProfileVerifyIn(Model):
    """verify: the card shows "verified". request_changes: the student sees the note and edits."""

    decision: Literal["verify", "request_changes"]
    note: str | None = Field(None, max_length=300, description="Needed when asking for changes")


class AlertOut(Model):
    id: ObjectIdStr
    kind: AlertKind
    student_id: ObjectIdStr
    student_name: str
    detail: str
    created_at: datetime

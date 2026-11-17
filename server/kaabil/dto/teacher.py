"""Teacher view of the student profile: the class, verifying profiles, alerts."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from kaabil.shared.common import Model, ObjectIdStr
from kaabil.shared.domain import AlertKind, ProfileFields, ProfileStatus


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
    student_id: ObjectIdStr
    name: str
    fields: ProfileFields
    status: ProfileStatus


class ProfileVerifyIn(Model):
    decision: Literal["verify", "request_changes"]
    note: str | None = Field(None, max_length=300)


class AlertOut(Model):
    id: ObjectIdStr
    kind: AlertKind
    student_id: ObjectIdStr
    student_name: str
    detail: str
    created_at: datetime

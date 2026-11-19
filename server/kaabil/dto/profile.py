"""The student's own profile: see, edit or delete it. The Kaabil Card."""

from __future__ import annotations

from datetime import datetime

from pydantic import Field

from kaabil.shared.common import Model, ObjectIdStr
from kaabil.shared.domain import Fact, FactKey, FactValue, KaabilCard, ProfileFields, ProfileStatus, Studies


class ProfileOut(Model):
    student_id: ObjectIdStr
    fields: ProfileFields
    facts: list[Fact]
    studies: Studies = Field(description="Class or course and place, read from the confirmed facts")
    status: ProfileStatus
    card: KaabilCard | None
    teacher_note: str | None = None
    verified_at: datetime | None = None
    updated_at: datetime


class ProfileUpdate(Model):
    """A student edit. Editing a verified profile sends it back to the teacher."""

    fields: ProfileFields


class FactIn(Model):
    key: FactKey
    value: FactValue
    said_as: str | None = Field(None, max_length=200)


class FactsConfirm(Model):
    """The student agreed at read-back: these facts become confirmed and rules may use them."""

    facts: list[FactIn] = Field(min_length=1)


class PublicCardOut(Model):
    """What anyone with the share link sees: first name only, and whether a teacher verified it."""

    card: KaabilCard

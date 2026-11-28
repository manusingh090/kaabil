"""The student's own profile: see, edit or delete it. The Kaabil Card."""

from __future__ import annotations

from datetime import datetime

from pydantic import Field

from kaabil.dto.missions import SkillProofOut
from kaabil.shared.common import Model, ObjectIdStr
from kaabil.shared.domain import Fact, FactKey, FactValue, KaabilCard, ProfileFields, ProfileStatus, Studies


class EndorsementOut(Model):
    """A mentor vouches for one of the student's skills (Mentors, PLAN_NEXT 4.4)."""

    id: ObjectIdStr
    skill: str
    note: str
    mentor_name: str
    organisation: str | None
    created_at: datetime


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
    proofs: list[SkillProofOut] = Field(
        default_factory=list, description="Teacher-signed Proofs of Skill from Village Missions"
    )
    endorsements: list[EndorsementOut] = Field(
        default_factory=list, description="Skills a mentor vouched for, shown next to the card"
    )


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
    """What anyone with the share link sees: first name only, whether a teacher verified it, and the
    Proofs of Skill a teacher signed (never the photos)."""

    card: KaabilCard
    proofs: list[SkillProofOut] = Field(default_factory=list)
    endorsements: list[EndorsementOut] = Field(default_factory=list)

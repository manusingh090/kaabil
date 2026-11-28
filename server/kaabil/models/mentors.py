"""Mentors and cohorts (PLAN_NEXT 4.4): organisations give mentors; each mentor runs cohorts of students
with a group chat, one-to-one chats, endorsements and referrals to the organisation's openings.

Demo build: open by design. Phone numbers are shown between mentors and their cohort members, and any
signed-in user may look at cohorts and member lists (see server/README.md, "Mentors and cohorts").
"""

from __future__ import annotations

from datetime import date, datetime
from typing import ClassVar

from pydantic import Field, HttpUrl, model_validator

from kaabil.models.base import Document, Index, UserDoc
from kaabil.shared.common import Lang, ObjectIdStr, Role, Slug, utcnow
from kaabil.shared.geo import GeoPoint
from kaabil.shared.mentors import (
    ConversationKind,
    MemberStatus,
    OpeningKind,
    OrganisationKind,
    ReferralStatus,
    hindi,
)


class Organisation(Document):
    """An NGO or company that gives mentors and openings. Added by the Kaabil team (seed script)."""

    collection: ClassVar[str] = "organisations"

    id: Slug = Field(alias="_id")
    name: str = Field(max_length=120)
    kind: OrganisationKind
    verified: bool = True
    district: str | None = Field(None, max_length=60)
    state: str | None = Field(None, max_length=60)
    about: str = Field("", max_length=600)
    updated_at: datetime = Field(default_factory=utcnow)


class Mentor(Document):
    """A mentor's profile. `_id` is the mentor's user id (role `mentor`)."""

    collection: ClassVar[str] = "mentors"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="point", keys=(("point", "2dsphere"),)),
        Index(name="careers", keys=(("career_ids", 1),)),
        Index(name="organisation", keys=(("organisation_id", 1),)),
    )

    id: ObjectIdStr = Field(alias="_id")
    organisation_id: Slug
    title: str = Field(max_length=120, examples=["Electrician, 12 years; runs a repair shop"])
    career_ids: list[Slug] = Field(default_factory=list, description="Paths this mentor can guide")
    languages: list[Lang] = Field(default_factory=hindi)
    help_offered: str = Field("", max_length=600)
    district: str | None = Field(None, max_length=60)
    state: str | None = Field(None, max_length=60)
    point: GeoPoint | None = Field(None, description="Centre of the area the mentor covers")
    active: bool = True
    updated_at: datetime = Field(default_factory=utcnow)


class Cohort(UserDoc):
    """A mentor's group of students on related paths. Open cohorts take students at once."""

    collection: ClassVar[str] = "cohorts"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="mentor", keys=(("mentor_id", 1),)),
        Index(name="careers", keys=(("career_ids", 1),)),
    )

    mentor_id: ObjectIdStr
    name: str = Field(max_length=80)
    about: str = Field("", max_length=600)
    career_ids: list[Slug] = Field(default_factory=list)
    district: str | None = Field(None, max_length=60)
    languages: list[Lang] = Field(default_factory=hindi)
    capacity: int = Field(30, ge=1, le=500)
    open: bool = Field(True, description="True: students join at once; False: the mentor accepts each")
    announce_only: bool = Field(False, description="Only the mentor posts in the group chat")
    pinned: str | None = Field(None, max_length=600, description="A note pinned at the top of the group")
    conversation_id: ObjectIdStr = Field(description="The cohort's group chat")


class CohortMember(UserDoc):
    collection: ClassVar[str] = "cohort_members"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="cohort_student_unique", keys=(("cohort_id", 1), ("student_id", 1)), unique=True),
        Index(name="student", keys=(("student_id", 1),)),
    )

    cohort_id: ObjectIdStr
    student_id: ObjectIdStr
    status: MemberStatus


class Conversation(UserDoc):
    """A group chat (one per cohort) or a one-to-one chat between a mentor and a student."""

    collection: ClassVar[str] = "conversations"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="members", keys=(("member_ids", 1), ("last_message_at", -1))),
        Index(
            name="direct_pair_unique",
            keys=(("pair", 1),),
            unique=True,
            partial_filter={"pair": {"$type": "string"}},
        ),
    )

    kind: ConversationKind
    cohort_id: ObjectIdStr | None = None
    member_ids: list[ObjectIdStr] = Field(default_factory=list, description="User ids, mentor included")
    pair: str | None = Field(None, description="Direct chats: 'mentorid:studentid', so there is only one")
    last_message_at: datetime | None = None
    last_text: str | None = Field(None, max_length=200)


class ChatMessage(UserDoc):
    """One message. `texts` holds the message in each language its readers use (translated once, on send)."""

    collection: ClassVar[str] = "mentor_messages"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="conversation_time", keys=(("conversation_id", 1), ("created_at", 1))),
    )

    conversation_id: ObjectIdStr
    sender_id: ObjectIdStr
    sender_role: Role
    lang: Lang = Field(description="The language it was written or spoken in")
    text: str = Field("", max_length=2000, description="As written, or as heard from the voice note")
    texts: dict[Lang, str] = Field(default_factory=dict, description="The text in each reader's language")
    translated: bool = Field(True, description="False when translation failed; readers see the original")
    voice_file_id: ObjectIdStr | None = None


class ConversationRead(UserDoc):
    """When a person last read a conversation, for unread counts."""

    collection: ClassVar[str] = "conversation_reads"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="conversation_user_unique", keys=(("conversation_id", 1), ("user_id", 1)), unique=True),
    )

    conversation_id: ObjectIdStr
    user_id: ObjectIdStr
    last_read_at: datetime


class Opening(Document):
    """A job, internship or task an organisation offers. Added by the Kaabil team for now."""

    collection: ClassVar[str] = "openings"
    indexes: ClassVar[tuple[Index, ...]] = (Index(name="careers", keys=(("career_ids", 1),)),)

    id: Slug = Field(alias="_id")
    organisation_id: Slug
    title: str = Field(max_length=120)
    kind: OpeningKind
    about: str = Field("", max_length=600)
    district: str | None = Field(None, max_length=60)
    state: str | None = Field(None, max_length=60)
    career_ids: list[Slug] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list, max_length=12)
    link: HttpUrl | None = None
    open_until: date | None = None
    updated_at: datetime = Field(default_factory=utcnow)


class Endorsement(UserDoc):
    """A mentor vouches for one skill of a student; shown next to the Kaabil Card."""

    collection: ClassVar[str] = "endorsements"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(
            name="student_mentor_skill_unique",
            keys=(("student_id", 1), ("mentor_id", 1), ("skill", 1)),
            unique=True,
        ),
    )

    mentor_id: ObjectIdStr
    student_id: ObjectIdStr
    skill: str = Field(min_length=1, max_length=80)
    note: str = Field("", max_length=300)


class Referral(UserDoc):
    """A mentor refers one of their mentees to a job: an organisation's opening, or an employer's vacancy
    published from WhatsApp (`employer_jobs`). Exactly one of the two ids is set."""

    collection: ClassVar[str] = "referrals"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="student", keys=(("student_id", 1),)),
        Index(name="mentor", keys=(("mentor_id", 1),)),
    )

    mentor_id: ObjectIdStr
    student_id: ObjectIdStr
    opening_id: Slug | None = None
    employer_job_id: ObjectIdStr | None = None
    note: str = Field("", max_length=300)
    status: ReferralStatus = "sent"

    @model_validator(mode="after")
    def _one_job(self) -> Referral:
        if (self.opening_id is None) == (self.employer_job_id is None):
            raise ValueError("a referral is for exactly one opening or one employer job")
        return self

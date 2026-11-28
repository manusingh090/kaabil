"""Mentors and cohorts: what the app sends and gets back (PLAN_NEXT 4.4). `EndorsementOut` is in
dto/profile.py (it shows next to the Kaabil Card).

Demo build, open by design: phone numbers are included so people can call each other, and each cohort
suggestion says why Kaabil suggested it (`why`).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import Field, HttpUrl

from kaabil.dto.profile import EndorsementOut, ProfileOut
from kaabil.shared.common import Lang, Model, ObjectIdStr, Role, Slug
from kaabil.shared.mentors import (
    ConversationKind,
    MemberStatus,
    OpeningKind,
    OrganisationKind,
    ReferralStatus,
    hindi,
)


class PersonOut(Model):
    id: ObjectIdStr
    name: str
    role: Role
    phone: str | None = Field(None, description="Full number, for the Call button")
    lang: Lang
    studies: str | None = Field(None, description="'Class 12' or 'B.Com, year 2'")
    place: str | None = Field(None, description="District, state")
    careers: list[str] = Field(default_factory=list, description="Titles of the student's plan paths")


class OrganisationOut(Model):
    id: Slug
    name: str
    kind: OrganisationKind
    verified: bool


class MentorBrief(Model):
    id: ObjectIdStr
    name: str
    phone: str | None
    title: str
    organisation: OrganisationOut | None


class CohortOut(Model):
    id: ObjectIdStr
    name: str
    about: str
    mentor: MentorBrief
    career_ids: list[Slug]
    career_titles: list[str]
    district: str | None
    languages: list[Lang]
    open: bool
    announce_only: bool
    pinned: str | None
    capacity: int
    members_count: int
    my_status: MemberStatus | None = Field(None, description="The caller's membership, if any")
    conversation_id: ObjectIdStr = Field(description="The group chat")
    score: float = Field(0, description="How well it fits the student (higher first)")
    why: list[str] = Field(default_factory=list, description="How Kaabil decided: paths, place, language")


class MemberOut(Model):
    person: PersonOut
    status: MemberStatus
    since: datetime


class CohortDetailOut(CohortOut):
    members: list[MemberOut]


class MentorOut(MentorBrief):
    career_ids: list[Slug]
    career_titles: list[str]
    languages: list[Lang]
    help_offered: str
    district: str | None
    state: str | None
    cohorts: list[CohortOut]


class CohortIn(Model):
    name: str = Field(min_length=1, max_length=80)
    about: str = Field("", max_length=600)
    career_ids: list[Slug] = Field(default_factory=list)
    district: str | None = Field(None, max_length=60)
    languages: list[Lang] = Field(default_factory=hindi)
    capacity: int = Field(30, ge=1, le=500)
    open: bool = True
    announce_only: bool = False


class CohortPatch(Model):
    name: str | None = Field(None, min_length=1, max_length=80)
    about: str | None = Field(None, max_length=600)
    open: bool | None = None
    announce_only: bool | None = None
    pinned: str | None = Field(None, max_length=600, description="Empty string clears the pin")


class MemberDecisionIn(Model):
    action: Literal["accept", "add", "remove"]


class SenderOut(Model):
    id: ObjectIdStr
    name: str
    role: Role


class MessageOut(Model):
    id: ObjectIdStr
    sender: SenderOut
    mine: bool
    text: str = Field(description="In the reader's language when a translation exists")
    original: str = Field(description="As written or heard")
    lang: Lang = Field(description="Language it was written or spoken in")
    translated: bool = Field(description="False when the reader sees the original because translation failed")
    has_voice: bool
    created_at: datetime


class ConversationOut(Model):
    id: ObjectIdStr
    kind: ConversationKind
    title: str
    cohort_id: ObjectIdStr | None
    other: PersonOut | None = Field(None, description="Direct chats: the other person, with their number")
    members_count: int
    can_post: bool = Field(description="False in an announce-only group for students")
    pinned: str | None = None
    last_message_at: datetime | None
    last_text: str | None
    unread: int


class MessagesOut(Model):
    conversation: ConversationOut
    messages: list[MessageOut]
    server_time: datetime = Field(description="Send as `after` on the next poll")


class TextMessageIn(Model):
    text: str = Field(min_length=1, max_length=2000)
    lang: Lang | None = Field(None, description="Defaults to the sender's app language")


class DirectIn(Model):
    user_id: ObjectIdStr = Field(description="The other person: a student (for a mentor) or a mentor")


class OpeningOut(Model):
    id: Slug
    title: str
    kind: OpeningKind
    organisation: OrganisationOut | None
    about: str
    district: str | None
    career_ids: list[Slug]
    skills: list[str]
    link: HttpUrl | None
    open_until: date | None


class EndorsementIn(Model):
    student_id: ObjectIdStr
    skill: str = Field(min_length=1, max_length=80)
    note: str = Field("", max_length=300)


class ReferralIn(Model):
    student_id: ObjectIdStr
    opening_id: Slug
    note: str = Field("", max_length=300)


class ReferralStatusIn(Model):
    status: ReferralStatus


class ReferralOut(Model):
    id: ObjectIdStr
    opening: OpeningOut | None
    student: PersonOut | None
    mentor_name: str
    note: str
    status: ReferralStatus
    created_at: datetime


class StudentPageOut(Model):
    """What a mentor sees about a student (demo build: everything the profile holds)."""

    person: PersonOut
    profile: ProfileOut | None
    cohorts: list[CohortOut]
    endorsements: list[EndorsementOut]
    referrals: list[ReferralOut]


__all__ = ["EndorsementOut"]

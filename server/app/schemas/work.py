"""Missions, credentials, mentors/threads, listings, modules, wallet, teacher, admin."""
import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.core import ORM, Lang, UserOut

# ---------------------------------------------------------------- missions and credentials


class MissionIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = ""
    steps: list[str] = Field(default_factory=list, max_length=20)
    skill_id: str | None = None
    pay_inr: int = Field(0, ge=0, le=100000)
    district: str


class MissionOut(ORM):
    id: uuid.UUID
    posted_by: uuid.UUID
    title: str
    description: str
    steps: list[str]
    skill_id: str | None
    pay_inr: int
    district: str
    status: str
    created_at: datetime


class AttemptIn(BaseModel):
    id: uuid.UUID | None = Field(None, description="Client UUID so offline retries stay idempotent")
    photo_keys: list[str] = Field(default_factory=list, max_length=10)
    audio_key: str | None = None
    transcript: str = ""


class AttemptOut(ORM):
    id: uuid.UUID
    mission_id: uuid.UUID
    user_id: uuid.UUID
    photo_keys: list[str]
    audio_key: str | None
    transcript: str
    ai_check: dict[str, Any]
    teacher_status: str
    review_note: str
    created_at: datetime


class CredentialOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    vc: dict[str, Any]
    signature: str
    issued_at: datetime
    verify_url: str


class WalletEntryOut(ORM):
    id: uuid.UUID
    amount_inr: int
    kind: str
    ref: str
    provider: str
    note: str
    created_at: datetime


class ApproveIn(BaseModel):
    approve: bool = True
    note: str = ""


class ApproveOut(BaseModel):
    attempt: AttemptOut
    credential: CredentialOut | None
    wallet_entry: WalletEntryOut | None


class IssueIn(BaseModel):
    user_id: uuid.UUID
    skill_id: str
    evidence: dict[str, Any] = Field(default_factory=dict)


class VerifyIn(BaseModel):
    vc: dict[str, Any]
    signature: str


class VerifyOut(BaseModel):
    valid: bool
    credential_id: uuid.UUID | None = None
    issuer: str
    public_key: str
    reason: str


class IssuerOut(BaseModel):
    issuer: str
    public_key: str
    algorithm: str = "Ed25519"


# ---------------------------------------------------------------- mentors and threads

class InviteIn(BaseModel):
    phone: str
    name: str = Field(min_length=1, max_length=120)
    workplace: str = ""
    city: str = ""
    student_id: uuid.UUID


class InviteOut(BaseModel):
    mentor_id: uuid.UUID
    thread_id: uuid.UUID
    join_code: str


class MentorVerifyIn(BaseModel):
    phone: str
    code: str


class ThreadOut(BaseModel):
    id: uuid.UUID
    student_id: uuid.UUID
    student_name: str
    mentor_id: uuid.UUID
    mentor_name: str
    mentor_workplace: str
    mentor_verified: bool
    teacher_id: uuid.UUID
    created_at: datetime


class MessageIn(BaseModel):
    text: str = Field("", max_length=4000)
    audio_key: str | None = None


class MessageOut(ORM):
    id: uuid.UUID
    thread_id: uuid.UUID
    sender_id: uuid.UUID
    audio_key: str | None
    text: str
    via: str
    created_at: datetime


# ---------------------------------------------------------------- listings and applications

class ListingIn(BaseModel):
    type: Literal["apprenticeship", "internship", "job"]
    title: str = Field(min_length=3, max_length=200)
    description: str = ""
    district: str
    stipend_inr: int | None = Field(None, ge=0)
    rule: dict[str, Any] | None = None
    source_url: str = ""


class ListingOut(ORM):
    id: uuid.UUID
    partner_id: uuid.UUID
    type: str
    title: str
    description: str
    district: str
    stipend_inr: int | None
    rule: dict[str, Any] | None
    source_url: str
    status: str
    created_at: datetime


class ListingForStudent(ListingOut):
    eligibility: Literal["eligible", "maybe", "no"] | None = None
    ask_fact: str | None = None


class ApplicationIn(BaseModel):
    target_type: Literal["listing", "scheme"]
    target_id: str


class ApplicationOut(ORM):
    id: uuid.UUID
    user_id: uuid.UUID
    target_type: str
    target_id: str
    status: str
    created_at: datetime


# ---------------------------------------------------------------- teacher modules and payments

class ModuleIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    lang: Lang = "hi"
    price_inr: int = Field(0, ge=0, le=5000)
    audio_key: str | None = None
    transcript: str = ""


class LessonOut(ORM):
    idx: int
    lang: str
    title: str
    text: str
    quiz: list[dict[str, Any]]


class ModuleOut(BaseModel):
    id: uuid.UUID
    teacher_id: uuid.UUID
    title: str
    lang: str
    price_inr: int
    status: str
    process_error: str
    created_at: datetime
    locked: bool
    lessons: list[LessonOut]


class BuyOut(BaseModel):
    purchase_id: uuid.UUID
    order_id: str
    provider: str
    amount_inr: int
    status: str
    key_id: str | None


# ---------------------------------------------------------------- wallet

class WalletOut(BaseModel):
    is_minor: bool
    credits_inr: int
    earnings_inr: int
    paid_out_inr: int
    payable_inr: int
    entries: list[WalletEntryOut]


class PayoutIn(BaseModel):
    amount_inr: int = Field(gt=0)


# ---------------------------------------------------------------- teacher (facilitator mode)

class StudentRow(BaseModel):
    id: uuid.UUID
    name: str
    class_id: uuid.UUID
    grade: int
    section: str
    has_profile: bool
    skills_count: int
    approved_missions: int
    pending_attempts: int


class FlagOut(BaseModel):
    student_id: uuid.UUID
    student_name: str
    kind: str
    message: str
    data: dict[str, Any] = Field(default_factory=dict)


class NominationIn(BaseModel):
    student_id: uuid.UUID
    target_type: Literal["listing", "scheme", "mission"]
    target_id: str
    note: str = ""


class NominationOut(ORM):
    id: uuid.UUID
    teacher_id: uuid.UUID
    student_id: uuid.UUID
    target_type: str
    target_id: str
    note: str
    created_at: datetime


# ---------------------------------------------------------------- partner and admin

class PartnerMissionOut(MissionOut):
    attempts: int
    approved: int


class PartnerListingOut(ListingOut):
    applications: int


ChangeTable = Literal["schemes", "careers", "courses", "exams", "skills"]


class ChangeRequestIn(BaseModel):
    target_table: ChangeTable
    target_id: str
    payload: dict[str, Any]
    reason: str = ""


class ChangeRequestOut(ORM):
    id: uuid.UUID
    submitted_by: uuid.UUID
    target_table: str
    target_id: str
    payload: dict[str, Any]
    reason: str
    status: str
    review_note: str
    created_at: datetime


class ReviewIn(BaseModel):
    approve: bool
    note: str = ""


class AdminUserIn(BaseModel):
    role: Literal["partner", "admin", "teacher"]
    partner_type: Literal["panchayat", "ngo", "employer"] | None = Field(
        None, description="Required when role is partner; decides what the account can do")
    phone: str
    name: str
    district: str | None = None


class MissionTemplate(BaseModel):
    id: str
    title: str
    description: str = ""
    steps: list[str] = Field(default_factory=list)
    skill_id: str | None = None
    pay_inr: int = 0


class TalentSkill(BaseModel):
    skill_id: str
    name: str
    verified_credentials: int | None = Field(description="Proof of Skill credentials; null when fewer than 3 (privacy)")
    students_with_skill: int | None = Field(description="Students whose Kaabil Card lists it; null when fewer than 3")


class TalentPoolOut(BaseModel):
    district: str | None
    students: int
    verified_students: int | None = Field(description="Students holding at least one credential; null when fewer than 3")
    skills: list[TalentSkill]
    note: str = "Counts only. Numbers below 3 are hidden so no student can be identified."


class StatsOut(BaseModel):
    students_onboarded: int
    profiles_built: int
    scholarships_found: int
    scholarship_value_inr: int
    applications: int
    missions_posted: int
    missions_approved: int
    money_unlocked_inr: int


class ReminderRunOut(BaseModel):
    sent: int
    skipped: int


__all__ = ["UserOut"]

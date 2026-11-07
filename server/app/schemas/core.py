"""Auth, consent, uploads, speech, profile, careers, plan, eligibility, sync."""
import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field

from app.core.roles import capabilities_for
from app.services.grounding import CitedSentence

Lang = Literal["hi", "mr", "en", "ta", "bn"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------- auth

class OtpRequest(BaseModel):
    phone: str = Field(examples=["+919800000001"])


class OtpSent(BaseModel):
    sent: bool = True
    provider: str


class VerifyRequest(BaseModel):
    phone: str
    code: str = Field(examples=["123456"])
    # Used only when the phone is new. Self-signup is limited to students and teachers.
    role: Literal["student", "teacher"] = "student"
    name: str = ""
    lang: Lang = "hi"
    district: str | None = None
    dob: date | None = None
    school_id: uuid.UUID | None = None
    create: bool = Field(True, description="False = log in only; an unknown phone returns 404 no_account "
                                           "(the partner portal uses this so it never creates student accounts)")


class UserOut(ORM):
    id: uuid.UUID
    role: str
    partner_type: str | None = None
    name: str
    lang: str
    district: str | None
    school_id: uuid.UUID | None
    dob: date | None
    consent_at: datetime | None
    guardian_consent: bool

    @computed_field(description="What this account may do; the server enforces these and the portal builds its menu from them")
    @property
    def capabilities(self) -> list[str]:
        return sorted(capabilities_for(self.role, self.partner_type))


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
    is_new: bool


class UserUpdate(BaseModel):
    name: str | None = None
    lang: Lang | None = None
    district: str | None = None
    dob: date | None = None
    school_id: uuid.UUID | None = None


# ---------------------------------------------------------------- consent

class ConsentIn(BaseModel):
    kind: Literal["app_use", "voice", "data_share", "guardian"]
    granted_by: Literal["self", "guardian", "teacher"] = "self"
    audio_key: str | None = None


class ConsentOut(ORM):
    id: uuid.UUID
    kind: str
    granted_by: str
    audio_key: str | None
    granted_at: datetime
    revoked_at: datetime | None


# ---------------------------------------------------------------- uploads and speech

class SignUploadIn(BaseModel):
    kind: Literal["audio", "photo"]
    ext: str = Field(examples=["m4a", "jpg"])
    content_type: str = Field(examples=["audio/mp4", "image/jpeg"])


class SignUploadOut(BaseModel):
    key: str
    upload_url: str
    method: str
    headers: dict[str, str]
    expires_at: int


class AsrOut(BaseModel):
    text: str
    provider: str


class TtsIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    lang: Lang = "hi"


# ---------------------------------------------------------------- profile

class ExtractIn(BaseModel):
    transcripts: list[str] = Field(min_length=1)
    lang: Lang = "hi"


class ProfileSkill(BaseModel):
    skill_id: str
    quote: str
    confidence: float = Field(0.7, ge=0, le=1)


class ProfileSkillOut(ProfileSkill):
    name: str = ""


class ProfileOut(BaseModel):
    user_id: uuid.UUID
    facts: dict[str, Any]
    skills: list[ProfileSkillOut]
    interests: dict[str, Any]
    constraints: dict[str, Any]
    source: str
    version: int


class ProfileUpdate(BaseModel):
    facts: dict[str, Any] | None = None
    constraints: dict[str, Any] | None = None
    interests: dict[str, Any] | None = None
    skills: list[ProfileSkill] | None = None


# ---------------------------------------------------------------- careers, future self, plan

class ScoreBreakdown(BaseModel):
    similarity: float
    demand: float
    reach: float
    wage: float


class CareerCard(BaseModel):
    id: str
    title: str
    title_local: str
    train_months: int | None
    train_cost_inr: int | None
    entry_wage_month_inr: int | None
    wage_5y_month_inr: int | None
    demand_tag: str
    odds: str
    score: float
    breakdown: ScoreBreakdown
    reasons: list[str]


class RecommendOut(BaseModel):
    fits: list[CareerCard]
    wildcards: list[CareerCard]


class SkillOut(ORM):
    id: str
    name_en: str
    name_hi: str
    name_mr: str


class CareerOut(ORM):
    id: str
    nco_code: str
    title_en: str
    title_hi: str
    title_mr: str
    nsqf_level: int | None
    skill_ids: list[str]
    train_months: int | None
    train_cost_inr: int | None
    entry_wage_month_inr: int | None
    wage_5y_month_inr: int | None
    needs_migration: bool
    demand_tag: str
    source_url: str


class FutureSelfIn(BaseModel):
    career_id: str
    question: str = Field(min_length=1, max_length=500)
    lang: Lang = "hi"


class FutureSelfOut(BaseModel):
    sentences: list[CitedSentence]
    fallback: bool
    source: Literal["llm", "template"]
    record_ids: list[str]


class PlanIn(BaseModel):
    career_id: str
    weekly_hours: int = Field(5, ge=1, le=40)


class PlanOut(ORM):
    id: uuid.UUID
    career_id: str
    weeks: list[dict[str, Any]]
    created_at: datetime


# ---------------------------------------------------------------- eligibility

class EligibilityIn(BaseModel):
    facts: dict[str, Any] = Field(default_factory=dict, description="Merged over the stored profile facts")
    scheme_ids: list[str] | None = None


class ReasonOut(BaseModel):
    text: str
    result: Literal["true", "false", "unknown"]


class SchemeResult(BaseModel):
    scheme_id: str
    name: str
    benefit_inr: int
    result: Literal["eligible", "maybe", "no"]
    ask_fact: str | None
    missing_facts: list[str]
    reasons: list[ReasonOut]
    documents: list[str]
    deadline: date | None
    apply_url: str
    source_url: str
    last_checked: date | None


class EligibilityOut(BaseModel):
    results: list[SchemeResult]
    facts_used: dict[str, Any]


# ---------------------------------------------------------------- sync

class SyncEventIn(BaseModel):
    id: uuid.UUID
    type: str = Field(max_length=48)
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    user_id: uuid.UUID | None = Field(None, description="Set by the teacher hub when relaying a student's event")


class SyncBatchIn(BaseModel):
    source: Literal["direct", "hub"] = "direct"
    hub_device_id: str | None = None
    events: list[SyncEventIn] = Field(max_length=500)


class RejectedEvent(BaseModel):
    id: uuid.UUID
    error: str


class SyncOut(BaseModel):
    accepted: list[uuid.UUID]
    duplicates: list[uuid.UUID]
    rejected: list[RejectedEvent]

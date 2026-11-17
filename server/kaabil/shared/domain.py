"""Domain shapes used by more than one layer (API, LangGraph state, agent outputs, MongoDB).

Defining them once keeps the app, the agents and the database talking about the same thing.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from kaabil.shared.common import (
    Amount,
    Clause,
    EligibilityStatus,
    Lang,
    Model,
    MonthsRange,
    ObjectIdStr,
    OfficialUrl,
    Probability,
    RupeeRange,
    Rupees,
    Slug,
    Verdict,
    utcnow,
)

# ---------------------------------------------------------------- Know me (Profile Agent)

ProfileField = Literal["daily_life", "interests", "skills", "goals", "proud_moment"]
PROFILE_FIELDS: tuple[ProfileField, ...] = ("daily_life", "interests", "skills", "goals", "proud_moment")
"""Interview order: the next question targets the first field not yet covered."""

ShortText = Annotated[str, Field(min_length=1, max_length=500)]
Tag = Annotated[str, Field(min_length=1, max_length=80)]


class ProfileFields(Model):
    """What the student told us, in simple English. Strengths and interests only, no labels."""

    daily_life: ShortText | None = None
    interests: list[Tag] = Field(default_factory=list, max_length=12)
    skills: list[Tag] = Field(default_factory=list, max_length=12)
    goals: list[Tag] = Field(default_factory=list, max_length=6)
    proud_moment: ShortText | None = None


ProfileStatus = Literal["draft", "waiting_teacher", "verified", "changes_requested"]
"""draft: interview running; waiting_teacher: student agreed at read-back; verified: teacher checked it."""


class KaabilCard(Model):
    """The shareable card. Only built from a profile the student agreed to; shared once verified."""

    first_name: str = Field(max_length=60)
    strengths: list[Tag] = Field(max_length=6)
    interests: list[Tag] = Field(max_length=6)
    goals: list[Tag] = Field(max_length=3)
    proud_moment: ShortText | None = None
    verified: bool = False
    verified_on: date | None = None
    share_code: str | None = Field(
        None, pattern=r"^[A-Z0-9]{8}$", description="Short code for the public card link; set once verified"
    )


# ---------------------------------------------------------------- facts (eligibility and careers)

FactKey = Literal[
    "age",
    "state",
    "district",
    "class_level",  # school class 9 to 12, or None for college students
    "course_level",  # school / iti / diploma / ug / pg
    "course_name",  # "B.Com", "ITI Electrician"
    "year_of_study",  # 1, 2, 3 ...
    "study_mode",  # regular / distance / open
    "institution_type",  # government / aided / local_body / private
    "class12_percentile",  # board percentile, 0 to 100
    "last_exam_percent",  # marks in the last exam, 0 to 100
    "family_income_inr_year",  # whole rupees per year
    "holds_other_scholarship",  # true / false
    "gender",
    "social_category",  # general / sc / st / obc / ews
    "disability",  # true / false
]
"""Every fact a hard rule may check. Add a key here before a rule can use it."""

SENSITIVE_FACTS: frozenset[FactKey] = frozenset(
    {"family_income_inr_year", "gender", "social_category", "disability"}
)
"""Never asked by the Profile Agent. Only Find money asks them, with consent, and they are skippable."""

FactValue = str | int | float | bool


class Fact(Model):
    key: FactKey
    value: FactValue
    said_as: str | None = Field(
        None, max_length=200, description="The student's own words, e.g. 'teen lakh', kept for the read-back"
    )
    confirmed: bool = Field(
        False, description="True once the student agreed at read-back. Rules only use confirmed facts"
    )
    source: Literal["student", "teacher", "document"] = "student"
    updated_at: datetime = Field(default_factory=utcnow)


# ---------------------------------------------------------------- Find money (Eligibility Agent)


class CriterionResult(Model):
    """One criterion of one scheme: what the AI judged, what the rule said, and the final verdict.

    Rules: a rule `not_met` vetoes the AI. If the AI and the rule disagree on anything else,
    the scheme gets `needs_teacher_check`.
    """

    criterion_id: str = Field(max_length=40, examples=["regular_course"])
    text: str = Field(max_length=300, examples=["Regular course only, not distance or correspondence"])
    ai_verdict: Verdict
    rule_verdict: Verdict | None = Field(None, description="None when no hard rule covers this criterion")
    final: Verdict
    clause: Clause
    reason: str = Field(max_length=300, description="Plain English, shown to the student after translation")


class DocumentNeeded(Model):
    document_id: Slug = Field(examples=["income_certificate"])
    name: str = Field(examples=["Income certificate"])
    have_it: bool | None = Field(None, description="None until the student says")


class Deadline(Model):
    opens_on: date | None = None
    closes_on: date | None = None
    next_round_note: str | None = Field(
        None, max_length=200, description="Shown when the deadline has passed"
    )


class SchemeResult(Model):
    scheme_id: Slug
    scheme_name: str = Field(description="The official name, never translated (glossary lock)")
    status: EligibilityStatus
    needs_teacher_check: bool = False
    criteria: list[CriterionResult]
    missing_documents: list[DocumentNeeded] = Field(default_factory=list)
    amounts: list[Amount] = Field(description="From the database, not the LLM")
    deadline: Deadline
    deadline_passed: bool
    apply_url: OfficialUrl
    rule_version: int = Field(ge=1)


# ---------------------------------------------------------------- Village Missions money


class PaySplit(Model):
    """Each mission is CSR-funded at ₹100: ₹70 student, ₹10 teacher, ₹20 Kaabil."""

    student: Rupees = 70
    teacher: Rupees = 10
    kaabil: Rupees = 20
    total: Rupees = 100

    @model_validator(mode="after")
    def _adds_up(self) -> Self:
        if self.student + self.teacher + self.kaabil != self.total:
            raise ValueError("student + teacher + kaabil must equal total")
        return self


# ---------------------------------------------------------------- app screens

ProfileStage = Literal["interview", "readback", "saved"]
Stage = ProfileStage | Literal["choose", "alert", "career_results", "eligibility_results"]
"""What the app shows next (the `stage` in every chat reply):
- interview: question screen; readback: summary with Yes / Change; saved: waiting for teacher check
- choose: the Guide was not sure, show the three buttons
- alert: calm message, no more questions (teacher was alerted)
- career_results / eligibility_results: cards for that workflow
"""


# ---------------------------------------------------------------- Plan my path (careers)

CourseLevel = Literal["school", "iti", "diploma", "ug", "pg", "certificate", "on_the_job"]
DemandLevel = Literal["low", "medium", "high"]


class EntryRoute(Model):
    """One way into a career: what to study, how long, what it costs."""

    title: str = Field(max_length=120, examples=["B.Com, then a Tally certificate"])
    min_qualification: CourseLevel
    duration_months: MonthsRange
    cost: RupeeRange
    course_ids: list[Slug] = Field(default_factory=list)


class FitScores(Model):
    interest: Probability
    skill: Probability
    reach: Probability = Field(description="Can the student get there: cost, time, distance")
    demand: Probability


# ---------------------------------------------------------------- Village Missions proof


class ProofRules(Model):
    min_photos: int = Field(1, ge=1, le=5)
    needs_gps: bool = True
    max_distance_m: int = Field(2000, ge=50, description="Photo GPS must be this close to the mission")
    open_from: datetime
    open_until: datetime


class ProofCheck(Model):
    """What the Proof Checker found. It only advises; the teacher signs."""

    shows_task: Verdict
    gps_ok: Verdict
    time_ok: Verdict
    reused_photo_of: ObjectIdStr | None = Field(None, description="Attempt whose photo has the same hash")
    notes: str = Field("", max_length=300)
    model: str = Field(max_length=80, examples=["qwen2.5-vl-7b"])
    checked_at: datetime


# ---------------------------------------------------------------- Door Openers and teacher view

OpportunityKind = Literal["apprenticeship", "job", "internship"]

AlertKind = Literal[
    "distress", "talent", "eligibility_check", "profile_to_verify", "chat_report", "big_choice"
]


class Lesson(Model):
    title: str = Field(max_length=120)
    lang: Lang
    body: str = Field(max_length=6000)
    audio_key: str | None = None

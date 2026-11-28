"""Domain shapes used by more than one layer (API, LangGraph state, agent outputs, MongoDB).

Defining them once keeps the app, the agents and the database talking about the same thing.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import Field, model_validator

from kaabil.shared.common import (
    Amount,
    Clause,
    EligibilityStatus,
    Lang,
    Model,
    OfficialUrl,
    Probability,
    Slug,
    Verdict,
    utcnow,
)

# ---------------------------------------------------------------- chat


class Choice(Model):
    """A tap answer offered with a question; the app sends `id` back as the form's `choice`."""

    id: Slug
    label: str = Field(min_length=1, max_length=60, description="In the student's language")


# ---------------------------------------------------------------- Know me (Profile Agent)

ProfileField = Literal["daily_life", "interests", "skills", "goals", "proud_moment"]
PROFILE_FIELDS: tuple[ProfileField, ...] = ("daily_life", "interests", "skills", "goals", "proud_moment")
"""Interview order: the next question targets the first field not yet covered."""

ShortText = Annotated[str, Field(min_length=1, max_length=500)]
Tag = Annotated[str, Field(min_length=1, max_length=80)]


def _not_skills(skills: list[str], interests: list[str]) -> list[str]:
    """Interests without the ones already listed as skills (the model sometimes copies them across)."""
    have = {s.strip().casefold() for s in skills}
    return [i for i in interests if i.strip().casefold() not in have]


class ProfileFields(Model):
    """What the student told us, in simple English. Strengths and interests only, no labels."""

    daily_life: ShortText | None = None
    interests: list[Tag] = Field(default_factory=list, max_length=12)
    skills: list[Tag] = Field(default_factory=list, max_length=12)
    goals: list[Tag] = Field(default_factory=list, max_length=6)
    proud_moment: ShortText | None = None

    @model_validator(mode="after")
    def _interests_are_not_skills(self) -> ProfileFields:
        # Also cleans profiles saved before this rule, whenever they are read.
        self.interests = _not_skills(self.skills, self.interests)
        return self


ProfileStatus = Literal["draft", "saved"]
"""draft: interview running; saved: the student agreed at read-back, and the Kaabil Card is made.
No one checks the profile: trust comes from mentor endorsements and mentor-signed Proofs of Skill."""

LEGACY_PROFILE_STATUS = frozenset({"waiting_teacher", "verified", "changes_requested"})
"""Statuses from before 2026-11-28, when a teacher checked each profile; read as `saved`."""


class KaabilCard(Model):
    """The shareable card, made as soon as the student agrees to their profile.

    Anyone with the share code can see it at once. There is no "verified" mark: next to the card the
    reader sees the skills a mentor vouched for and the Proofs of Skill a mentor signed.
    """

    @model_validator(mode="before")
    @classmethod
    def _drop_teacher_check(cls, data: object) -> object:
        # Cards saved before 2026-11-28 carry the teacher's check; it is no longer shown or kept.
        if isinstance(data, dict) and ("verified" in data or "verified_on" in data):
            return {k: v for k, v in data.items() if k not in ("verified", "verified_on")}
        return data

    first_name: str = Field(max_length=60)
    lang: Lang = Field(
        "en", description="Language of the card's text; saved in English, translated when shown"
    )
    studies: str | None = Field(None, max_length=120, examples=["B.Com, year 2"])
    place: str | None = Field(None, max_length=130, examples=["Satara, Maharashtra"])
    strengths: list[Tag] = Field(max_length=6)
    interests: list[Tag] = Field(max_length=6)
    goals: list[Tag] = Field(max_length=3)
    proud_moment: ShortText | None = None
    share_code: str | None = Field(
        None,
        pattern=r"^[A-Z0-9]{8}$",
        description="Code for the public card link; made when the profile is first saved, then kept",
    )

    @model_validator(mode="after")
    def _interests_are_not_strengths(self) -> KaabilCard:
        self.interests = _not_skills(self.strengths, self.interests)
        return self


class CardText(Model):
    """The card's words in one language, saved so each language is translated only once.

    `source` is a fingerprint of the English words; when the card changes, it no longer matches and
    the card is translated again.
    """

    source: str = Field(max_length=64)
    studies: str | None = Field(None, max_length=300)
    place: str | None = Field(None, max_length=300)
    strengths: list[str] = Field(default_factory=list, max_length=6)
    interests: list[str] = Field(default_factory=list, max_length=6)
    goals: list[str] = Field(default_factory=list, max_length=3)
    proud_moment: str | None = Field(None, max_length=1500)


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
    "school_stream",  # Class 11-12 only: science_pcb / science_pcm / science / commerce / arts / vocational
    "can_relocate",  # how far the student can go to study: home / district / state / anywhere
]
"""Every fact a hard rule may check. Add a key here before a rule can use it."""

SchoolStream = Literal["science_pcb", "science_pcm", "science", "commerce", "arts", "vocational"]
Reach = Literal["home", "district", "state", "anywhere"]
CAREER_FACTS: tuple[FactKey, ...] = ("school_stream", "age", "can_relocate")
"""What Plan my path asks for when Know me has not got it: the stream (Class 11-12 only), age (for
age-limited routes) and how far the student can go to study (city-only routes)."""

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


# ---------------------------------------------------------------- studies (asked first in Know me)

CourseLevel = Literal["school", "iti", "diploma", "ug", "pg"]
COURSE_LEVELS: tuple[CourseLevel, ...] = ("school", "iti", "diploma", "ug", "pg")
STUDY_FACTS: tuple[FactKey, ...] = (
    "course_level",
    "class_level",
    "course_name",
    "year_of_study",
    "district",
    "state",
)
"""The facts Know me asks for before the five questions, and the student can edit on their profile."""

PlaceName = Annotated[str, Field(min_length=1, max_length=60)]
_LEVEL_NAMES: dict[CourseLevel, str] = {
    "school": "School",
    "iti": "ITI",
    "diploma": "Diploma",
    "ug": "Graduation",
    "pg": "Post-graduation",
}


class Studies(Model):
    """Class or course and where the student studies. Stored as confirmed facts on the profile."""

    course_level: CourseLevel | None = None
    class_level: int | None = Field(None, ge=9, le=12, description="School class; only for school")
    course_name: Tag | None = Field(None, examples=["B.Com", "ITI Electrician"])
    year_of_study: int | None = Field(None, ge=1, le=6, description="Year of the course; not for school")
    district: PlaceName | None = None
    state: PlaceName | None = None

    def is_empty(self) -> bool:
        return all(v is None for v in self.model_dump().values())

    def facts(self) -> list[Fact]:
        """Confirmed facts for each known value (the student agreed at read-back or typed it)."""
        values = self.model_dump()
        return [
            Fact(key=key, value=values[key], confirmed=True) for key in STUDY_FACTS if values[key] is not None
        ]

    @classmethod
    def from_facts(cls, facts: list[Fact]) -> Studies:
        known = {f.key: f.value for f in facts if f.key in STUDY_FACTS}
        try:
            return cls.model_validate(known)
        except ValueError:
            return cls()

    def label(self) -> str | None:
        """'Class 10', 'B.Com, year 2', 'ITI Electrician' or 'Graduation'."""
        if self.class_level is not None:
            return f"Class {self.class_level}"
        name = self.course_name or (_LEVEL_NAMES[self.course_level] if self.course_level else None)
        if name is None:
            return None
        return f"{name}, year {self.year_of_study}" if self.year_of_study else name

    def place(self) -> str | None:
        parts = [p for p in (self.district, self.state) if p]
        return ", ".join(parts) or None


def merge_study_facts(facts: list[Fact], studies: Studies) -> list[Fact]:
    """Replace the study facts with [studies]; keep every other fact (for Find money) as it is."""
    return [f for f in facts if f.key not in STUDY_FACTS] + studies.facts()


# ---------------------------------------------------------------- Find money (used by the draft graph state)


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
    short_name: str = Field("", max_length=60, description="Also never translated")
    benefit: str = Field("", max_length=300, description="What it pays, from the catalogue")
    status: EligibilityStatus
    needs_teacher_check: bool = False
    criteria: list[CriterionResult]
    missing_documents: list[DocumentNeeded] = Field(default_factory=list)
    amounts: list[Amount] = Field(description="From the database, not the LLM")
    deadline: Deadline
    deadline_passed: bool
    apply_url: OfficialUrl
    rule_version: int = Field(ge=1)


# ---------------------------------------------------------------- app screens

ProfileStage = Literal["interview", "readback", "saved"]
CareerStage = Literal["career_questions", "career_readback", "career_results"]
EligibilityStage = Literal[
    "eligibility_consent", "eligibility_questions", "eligibility_readback", "eligibility_results"
]
Stage = ProfileStage | CareerStage | EligibilityStage | Literal["choose", "alert"]
"""What the app shows next (the `stage` in every chat reply):
- interview: question screen; readback: summary with Yes / Change; saved: waiting for teacher check
- choose: the Guide was not sure, show the three buttons
- alert: calm message, no more questions (teacher was alerted)
- career_questions: Plan my path asks what it still needs (stream, age, how far the student can go)
- career_readback: those answers read back with Yes / Change
- career_results / eligibility_results: cards for that workflow
- eligibility_consent: Find money asks whether it may ask private details (income, gender); Yes / No
- eligibility_questions / eligibility_readback: what Find money still needs, then Yes / Change
"""


# ---------------------------------------------------------------- used by the draft agent contracts


class FitScores(Model):
    """Career Agent scores (integrations/agents/career.py)."""

    interest: Probability
    skill: Probability
    reach: Probability = Field(description="Can the student get there: cost, time, distance")
    demand: Probability


# ---------------------------------------------------------------- Plan my path (Career Agent)

RouteStatus = Literal["now", "after_current", "with_step"]
"""now: the student meets the entry rule; after_current: once the current class or course is done;
with_step: reachable after a choice first (e.g. Science with Biology in Class 11)."""

Fit = Literal["strong", "good", "possible"]


class WhyPoint(Model):
    point: str = Field(min_length=1, max_length=300, description="To the student, as 'you'")
    quote: str | None = Field(None, max_length=300, description="The student's own words it rests on")


class CareerRouteCard(Model):
    id: Slug
    label: str = Field(max_length=300)
    where: str = Field(max_length=20)
    duration: str = Field(max_length=120)
    cost_min: int = Field(ge=0, description="Whole rupees, from the catalogue")
    cost_max: int = Field(ge=0, description="Whole rupees, from the catalogue")
    cost_note: str | None = Field(None, max_length=300)
    steps: list[str] = Field(max_length=10)
    status: RouteStatus
    status_reasons: list[str] = Field(default_factory=list, max_length=6)


class CareerCard(Model):
    """One suggested path. Facts come from the catalogue; `why`, `watch_out`, `first_steps` and
    `headline` are written by the LLM and have money and percentages removed by code."""

    career_id: Slug
    title: str = Field(max_length=120, description="In the student's language when the catalogue has it")
    sector: str = Field(max_length=60)
    stem: bool
    work_type: list[str] = Field(max_length=3)
    summary: str = Field(max_length=300)
    fit: Fit
    added_by: Literal["agent", "you_named_it", "balance"] = "agent"
    route: CareerRouteCard
    other_routes: list[Slug] = Field(default_factory=list)
    watch_outs: list[str] = Field(default_factory=list, max_length=6, description="Rules' and agent's")
    why: list[WhyPoint] = Field(default_factory=list, max_length=4)
    first_steps: list[str] = Field(default_factory=list, max_length=4)
    headline: str | None = Field(None, max_length=200)
    earn_after: str = Field(max_length=120)
    pay_start: str = Field(max_length=200)
    pay_basis: Literal["official", "estimate"]


class RuledOut(Model):
    career_id: Slug
    title: str = Field(max_length=120)
    reason: str = Field(max_length=300)


# ---------------------------------------------------------------- teacher alerts

AlertKind = Literal["distress", "profile_to_verify", "eligibility_check", "mission_to_sign"]
"""Kinds of the old teacher alerts (`alerts` collection, kept for the teacher endpoints). Since 2026-11-28
the student's mentor gets these as in-app notifications instead (`MentorService.alert_mentor`).
distress: the Profile Agent stopped. eligibility_check: the rules and the AI differ on a scheme.
mission_to_sign: a Village Mission photo waits for approval. profile_to_verify: no longer made (profiles
are not checked); kept so older alerts still read."""

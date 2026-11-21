"""LangGraph state. The graph runs once per student message; the checkpointer saves this state
under the thread id after every run and loads it on the next one (docs/PROFILE_FLOW.md section 6).

Agents only see simple English. `lang` is kept so the backend can translate the reply back.
LangGraph accepts a Pydantic model as the state schema: `StateGraph(GuideState)`. Each node returns
a dict with only the keys it changes.
"""

from __future__ import annotations

from typing import Any, Literal, TypedDict

from pydantic import Field

from kaabil.integrations.graph.decider import Decision
from kaabil.shared.common import ClientId, Lang, Model, ObjectIdStr, Slug, Workflow
from kaabil.shared.domain import (
    CareerCard,
    Choice,
    Fact,
    FactValue,
    ProfileField,
    ProfileFields,
    ProfileStage,
    Reach,
    RuledOut,
    SchemeResult,
    SchoolStream,
    Stage,
    Studies,
)

MAX_QUESTIONS = 5
"""Profile interview: at most five questions. A re-ask of an unclear answer does not count, nor does
the studies question asked before them."""


class TurnInput(TypedDict, total=False):
    """Only per-turn inputs may replace checkpoint values; clients cannot replace agent work."""

    thread_id: ObjectIdStr
    student_id: ObjectIdStr
    message_id: ClientId
    lang: Lang
    message: str
    button: Workflow | None
    choice: str | None
    action: Literal["start", "answer", "agree", "change"]
    request_hash: str
    known: dict[str, Any]
    """Set by the service from MongoDB (the saved profile and facts), never from the chat form."""


class ProfileWork(Model):
    """The Profile Agent's own part of the state."""

    stage: ProfileStage = "interview"
    fields: ProfileFields = Field(default_factory=ProfileFields)
    covered: list[ProfileField] = Field(default_factory=list)
    asked: int = Field(0, ge=0, le=MAX_QUESTIONS)
    retried: bool = Field(False, description="Already re-asked the current question once")
    last_question: str | None = Field(None, description="English; sent to the Decider with the answer")
    readback: str | None = Field(None, description="The summary the student is asked to agree with")
    question_field: ProfileField | None = None
    skipped: list[ProfileField] = Field(default_factory=list, description="Unclear after one re-ask")
    studies: Studies = Field(default_factory=Studies, description="Class or course and place, asked first")
    studies_asked: bool = Field(False, description="The studies question was asked (only at the start)")
    asking_studies: bool = Field(False, description="The last question was the studies question")
    name: str | None = Field(None, max_length=40, description="Said at the start; saved on the account")
    age: int | None = Field(None, ge=10, le=35, description="Said at the start; saved as a confirmed fact")
    intro_asked: bool = Field(False, description="The name and age question was asked (only at the start)")
    asking_intro: bool = Field(False, description="The last question was the name and age question")
    age_checked: bool = Field(False, description="Asked once to check an age that does not fit the class")
    clarifying: bool = Field(False, description="The last question asked which of two answers is right")
    clarified: int = Field(0, ge=0, description="Clarifying questions asked so far (at most 2)")
    off_topic: int = Field(0, ge=0, description="Off-topic questions answered so far (at most 2)")


class KnownStudent(Model):
    """What the service loaded from MongoDB before this turn. Agents read it; nobody writes it back."""

    name: str = Field("", max_length=80, description="The account's name; Know me asks it when empty")
    profile_saved: bool = False
    fields: ProfileFields = Field(default_factory=ProfileFields)
    studies: Studies = Field(default_factory=Studies)
    facts: dict[str, FactValue] = Field(default_factory=dict, description="Confirmed facts by key")
    excluded: list[Slug] = Field(default_factory=list, description="Paths the student said do not fit")
    sensitive_consent: bool = Field(False, description="Agreed to be asked income, gender and similar")


class CareerFacts(Model):
    """Answers Plan my path asked for in this conversation (confirmed at read-back)."""

    school_stream: SchoolStream | None = None
    age: int | None = Field(None, ge=10, le=40)
    can_relocate: Reach | None = None


CareerAsk = Literal["studies", "school_stream", "age", "can_relocate"]


class CareerWork(Model):
    """The Career Agent's own part of the state (docs: server/LANGGRAPH.md, Plan my path)."""

    stage: Literal["idle", "questions", "readback", "results"] = "idle"
    asking: list[CareerAsk] = Field(default_factory=list, description="What the last question asked")
    asked: list[CareerAsk] = Field(default_factory=list, description="Asked once already; not asked again")
    retried: bool = False
    last_question: str | None = None
    readback: str | None = None
    studies: Studies = Field(default_factory=Studies, description="Only if Know me had none")
    facts: CareerFacts = Field(default_factory=CareerFacts)
    cards: list[CareerCard] = Field(default_factory=list)
    career_ids: list[str] = Field(default_factory=list, description="Fits shown in the last answer")
    ruled_out: list[RuledOut] = Field(default_factory=list)
    excluded: list[Slug] = Field(default_factory=list, description="Rejected in this conversation")
    summary: str = Field("", max_length=1000)
    profile_read: str = Field("", max_length=400)


MoneyAsk = Literal[
    "study_mode",
    "institution_type",
    "class12_percentile",
    "holds_other_scholarship",
    "family_income_inr_year",
    "gender",
]
"""Facts Find money may ask for. Income and gender are private: asked only after consent, skippable."""


class EligibilityWork(Model):
    """The Eligibility Agent's own part of the state (docs: server/LANGGRAPH.md, Find money)."""

    stage: Literal["idle", "consent", "questions", "readback", "results"] = "idle"
    consent: bool | None = Field(None, description="This conversation's answer to the consent question")
    asking: list[MoneyAsk] = Field(default_factory=list, description="What the last question asked")
    asked: list[MoneyAsk] = Field(default_factory=list, description="Asked once already; not asked again")
    retried: bool = False
    last_question: str | None = None
    readback: str | None = None
    pending_facts: list[Fact] = Field(
        default_factory=list, description="Facts heard but not yet confirmed at read-back"
    )
    results: list[SchemeResult] = Field(default_factory=list)
    facts_used: list[str] = Field(default_factory=list)
    summary: str = Field("", max_length=1500)


class GuideState(Model):
    # this turn's input
    thread_id: ObjectIdStr
    student_id: ObjectIdStr
    message_id: ClientId
    lang: Lang
    message: str = Field(
        "",
        max_length=4000,
        description="This turn's message in simple English; empty when the student tapped a button",
    )
    button: Workflow | None = Field(None, description="Know me / Plan my path / Find money tapped")
    choice: Slug | None = Field(None, description="A tapped answer from the last reply's choices")
    action: Literal["start", "answer", "agree", "change"] = "answer"
    request_hash: str = ""

    # routing
    decision: Decision | None = None
    active_agent: Workflow | None = None
    stage: Stage = "choose"

    # per-agent work, kept between turns
    profile: ProfileWork = Field(default_factory=ProfileWork)
    career: CareerWork = Field(default_factory=CareerWork)
    eligibility: EligibilityWork = Field(default_factory=EligibilityWork)
    known: KnownStudent = Field(default_factory=KnownStudent)

    # this turn's output
    reply: str = Field("", max_length=4000, description="English; the backend translates it")
    alert_teacher: bool = False
    save_profile: bool = False
    save_career_facts: bool = False
    save_career_plan: bool = False
    save_sensitive_consent: bool = False
    save_eligibility_facts: bool = False
    save_eligibility_check: bool = False
    buttons: list[Workflow] = Field(default_factory=list)
    choices: list[Choice] = Field(default_factory=list, description="Tap answers for this turn's question")

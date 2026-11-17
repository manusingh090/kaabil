"""LangGraph state. The graph runs once per student message; the checkpointer saves this state
under the thread id after every run and loads it on the next one (docs/PROFILE_FLOW.md section 6).

Agents only see simple English. `lang` is kept so the backend can translate the reply back.
LangGraph accepts a Pydantic model as the state schema: `StateGraph(GuideState)`. Each node returns
a dict with only the keys it changes.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from kaabil.schemas.common import ClientId, Lang, Model, ObjectIdStr, Workflow
from kaabil.schemas.domain import Fact, ProfileField, ProfileFields, SchemeResult
from kaabil.schemas.graph.decider import Decision

ProfileStage = Literal["interview", "readback", "saved"]
Stage = ProfileStage | Literal["choose", "alert", "career_results", "eligibility_results"]
"""What the app shows next:
- interview: question screen; readback: summary with Yes / Change; saved: waiting for teacher check
- choose: the Guide was not sure, show the three buttons
- alert: calm message, no more questions (teacher was alerted)
- career_results / eligibility_results: cards for that workflow
"""

MAX_QUESTIONS = 5
"""Profile interview: at most five questions. A re-ask of an unclear answer does not count."""


class ProfileWork(Model):
    """The Profile Agent's own part of the state."""

    stage: ProfileStage = "interview"
    fields: ProfileFields = Field(default_factory=ProfileFields)
    covered: list[ProfileField] = Field(default_factory=list)
    asked: int = Field(0, ge=0, le=MAX_QUESTIONS)
    retried: bool = Field(False, description="Already re-asked the current question once")
    last_question: str | None = Field(None, description="English; sent to the Decider with the answer")
    readback: str | None = Field(None, description="The summary the student is asked to agree with")


class CareerWork(Model):
    """Career Agent state. Filled when the Career Agent is built."""

    career_ids: list[str] = Field(default_factory=list, description="Fits shown in the last answer")


class EligibilityWork(Model):
    """Eligibility Agent state, including numbers waiting for the student's read-back."""

    pending_facts: list[Fact] = Field(
        default_factory=list, description="Facts heard but not yet confirmed at read-back"
    )
    results: list[SchemeResult] = Field(default_factory=list)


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
    action: Literal["start", "answer", "agree", "change"] = "answer"

    # routing
    decision: Decision | None = None
    active_agent: Workflow | None = None
    stage: Stage = "choose"

    # per-agent work, kept between turns
    profile: ProfileWork = Field(default_factory=ProfileWork)
    career: CareerWork = Field(default_factory=CareerWork)
    eligibility: EligibilityWork = Field(default_factory=EligibilityWork)

    # this turn's output
    reply: str = Field("", max_length=2000, description="English; the backend translates it")
    alert_teacher: bool = False

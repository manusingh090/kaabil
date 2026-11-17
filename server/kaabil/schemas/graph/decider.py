"""The questions the Guide asks the Decider each turn, and the thresholds routing uses.

From docs/PROFILE_FLOW.md section 4. One Decider call per student message; every key is answered
in parallel. A key that is missing, refused or failed counts as "not answered" (None), never as "no".
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from kaabil.schemas.common import Model, Probability, Workflow

DecisionKey = Literal[
    "distress",
    "route",
    "clear_answer",
    "has_daily_life",
    "has_interests",
    "has_skills",
    "has_goals",
    "has_proud_moment",
    "agrees",
]

QUESTIONS: dict[DecisionKey, str] = {
    "distress": "Does the student sound upset, unsafe or in crisis?",
    "route": "Which workflow is the student asking for: profile, career, eligibility or other?",
    "clear_answer": "Is this a clear reply to the question, with real detail?",
    "has_daily_life": "Does the student describe their daily life or routine?",
    "has_interests": "Does the student say what they enjoy?",
    "has_skills": "Does the student show something they can do?",
    "has_goals": "Does the student say what they want to become or achieve?",
    "has_proud_moment": "Does the student describe something they did well?",
    "agrees": "Does the student agree the summary is correct?",
}

ALWAYS_ASKED: tuple[DecisionKey, ...] = ("distress", "route")
INTERVIEW_KEYS: tuple[DecisionKey, ...] = (
    "clear_answer",
    "has_daily_life",
    "has_interests",
    "has_skills",
    "has_goals",
    "has_proud_moment",
)
READBACK_KEYS: tuple[DecisionKey, ...] = ("agrees",)

# Starting guesses; tune on real student answers.
DISTRESS_THRESHOLD = 0.7
ROUTE_THRESHOLD = 0.6
YES_THRESHOLD = 0.5

RouteChoice = Workflow | Literal["other"]


class RouteDecision(Model):
    choice: RouteChoice
    probability: Probability


class Decision(Model):
    """One turn's Decider answers. None = not asked or not answered.

    Routing order (in code, not the LLM):
    1. distress above DISTRESS_THRESHOLD: alert the teacher
    2. an agent is already active: stay with it
    3. a button was tapped: that agent
    4. route above ROUTE_THRESHOLD and not "other": that agent
    5. otherwise: ask the student, showing the three buttons
    """

    distress: Probability | None = None
    route: RouteDecision | None = None
    clear_answer: Probability | None = None
    has_daily_life: Probability | None = None
    has_interests: Probability | None = None
    has_skills: Probability | None = None
    has_goals: Probability | None = None
    has_proud_moment: Probability | None = None
    agrees: Probability | None = None
    failed: bool = Field(False, description="The Decider call failed or refused; every key is None")

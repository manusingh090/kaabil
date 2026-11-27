"""Plan my path: the student's latest plan, one path in full, and feedback on a path.

The plan itself is made in the chat (`POST /chat/turn` with `button=career`); these endpoints read it
back, open a path, and record "this doesn't fit" / "I'm interested".
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from kaabil.dto.career_money import CostSummary
from kaabil.dto.map import CareerNearby
from kaabil.shared.careers import Link, Pay, Source
from kaabil.shared.common import Lang, Model, Slug
from kaabil.shared.domain import CareerCard, RuledOut


class CareerPlanOut(Model):
    lang: Lang
    summary: str = Field(description="English; the chat reply carried the translated, spoken version")
    cards: list[CareerCard]
    ruled_out: list[RuledOut] = Field(description="Paths the entry rules ruled out, and why")
    excluded: list[Slug] = Field(description="Paths the student said do not fit")
    updated_at: datetime
    costs: list[CostSummary] = Field(
        default_factory=list,
        description="Net cost and payback for each card's route that has cost data (GET /careers/{id}/cost)",
    )
    nearby: list[CareerNearby] = Field(
        default_factory=list,
        description="Institutes, mentors and openings near the student for each card's path (GET /map)",
    )


class RouteForMe(Model):
    id: Slug
    label: str
    where: str
    duration: str
    cost_min: int = Field(ge=0, description="Whole rupees")
    cost_max: int = Field(ge=0, description="Whole rupees")
    cost_note: str | None = None
    steps: list[str]
    status: Literal["now", "after_current", "with_step", "blocked"] = Field(
        description="For this student, from their confirmed facts"
    )
    reasons: list[str]
    watch_outs: list[str]


class CareerPathOut(Model):
    """One path in full. Every fact is from the checked catalogue; pay says official or estimate."""

    career_id: Slug
    title: str
    sector: str
    stem: bool
    work_type: list[str]
    summary: str
    routes: list[RouteForMe]
    learn: list[str] = Field(description="What you study (typical syllabus)")
    official_modules: list[str] = Field(
        default_factory=list, description="From the government curriculum, approved by a person"
    )
    official_source: str | None = None
    ladder: list[str] = Field(description="What you can become, step by step")
    pay: Pay
    earn_after: str
    skills_now: list[str]
    free_learning: list[Link]
    sources: list[Source]
    state_link: Link | None = Field(None, description="The recruitment board for the student's state")


class CareerFeedbackIn(Model):
    career_id: Slug
    verdict: Literal["interested", "not_fit"]
    reason: str | None = Field(None, max_length=300, description="In the student's words")


class CareerFeedbackOut(Model):
    career_id: Slug
    verdict: Literal["interested", "not_fit"]
    excluded: list[Slug] = Field(
        description="Left out of the next plan. Send /chat/turn with button=career to re-rank now"
    )

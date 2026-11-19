"""Career Agent (Plan my path): what each LLM call must return. Code validates and guards everything.

Careers come only from the catalogue; numbers come from MongoDB. None of these models has a field for
money, dates or links, and code removes any money or percentage the LLM writes into free text.
Lengths are loose on purpose: a long sentence is trimmed by code instead of failing the whole answer.
"""

from __future__ import annotations

from pydantic import Field

from kaabil.integrations.agents.profile import StudiesOut
from kaabil.shared.common import Model
from kaabil.shared.domain import Fit, Reach, SchoolStream


class CareerFactsOut(Model):
    """The answer to Plan my path's question about what it still needs."""

    studies: StudiesOut | None = Field(None, description="Only when the question asked for class or course")
    school_stream: SchoolStream | None = Field(
        None,
        description="Class 11-12 subjects: science_pcb, science_pcm, science, commerce, arts, vocational",
    )
    age: int | None = Field(None, description="Age in years, only if the student said it")
    can_relocate: Reach | None = Field(
        None, description="home (only from home), district, state, or anywhere they can go to study"
    )
    quote: str | None = Field(None, max_length=1000, description="Exact words from student_message")


class WhyOut(Model):
    point: str = Field(max_length=600, description="To the student as 'you'; links their words to the path")
    quote: str | None = Field(None, max_length=600, description="Their exact words from the profile")


class PickOut(Model):
    career_id: str = Field(max_length=64, description="Must be an id from the shortlist")
    route_id: str = Field(max_length=64, description="One of that career's listed route options")
    fit: Fit
    why: list[WhyOut] = Field(default_factory=list)
    watch_out: str | None = Field(None, max_length=600)
    first_steps: list[str] = Field(default_factory=list)
    headline: str | None = Field(None, max_length=400, description="One line: what this path is for them")


class ChoiceOut(Model):
    career_id: str = Field(max_length=64, description="Must be an id from the shortlist")
    route_id: str = Field(max_length=64, description="One of that career's listed route options")
    fit: Fit


class CareerChooseOut(Model):
    """Step 1 of a plan, one short call: which paths and routes, best fit first. No explanations."""

    picks: list[ChoiceOut] = Field(description="5 to 7 paths, best fit first")
    summary: str = Field(max_length=1200, description="Two short spoken sentences naming the top paths")
    profile_read: str = Field("", max_length=600, description="What drove the choices, one sentence")


class CareerExplainOut(Model):
    """Step 2, one call per card, all at the same time: why this path fits this student."""

    why: list[WhyOut] = Field(default_factory=list)
    watch_out: str | None = Field(None, max_length=600)
    first_steps: list[str] = Field(default_factory=list)
    headline: str | None = Field(None, max_length=400, description="One line: what this path is for them")


class RejectOut(Model):
    career_id: str = Field(max_length=64)
    quote: str = Field(max_length=600, description="Exact words from student_message")


class CareerRejectOut(Model):
    """A message after the results: which shown paths the student says do not fit."""

    rejects: list[RejectOut] = Field(default_factory=list)

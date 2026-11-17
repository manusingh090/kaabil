"""Plan my path: every career that fits, with time, cost, income and an entry route."""

from __future__ import annotations

from datetime import datetime

from pydantic import Field

from kaabil.schemas.agents.career import FitScores
from kaabil.schemas.common import Model, MonthsRange, RupeeRange, Slug
from kaabil.schemas.db.catalog import DemandLevel, EntryRoute


class CareerOption(Model):
    career_id: Slug
    title: str = Field(description="In the student's language")
    summary: str
    fit: FitScores
    why: str
    time: MonthsRange
    cost: RupeeRange
    income_start: RupeeRange
    demand: DemandLevel
    route: EntryRoute = Field(description="The suggested entry route")
    first_steps: list[str]
    low_cost: bool = Field(description="Every answer includes at least one low-cost option")
    near_home: bool = Field(description="Every answer includes at least one near-home option")
    talk_first: bool = Field(
        description="Big choice (moving city, high fees): talk to a teacher or parent first"
    )


class CareerOptionsOut(Model):
    options: list[CareerOption] = Field(description="Every fit, no fixed number")
    catalog_version: str
    generated_at: datetime


class InstituteOut(Model):
    institute_id: Slug
    name: str
    regulator: str
    approval_id: str
    district: str | None
    annual_fees: RupeeRange | None


class CareerDetailOut(Model):
    career_id: Slug
    title: str
    summary: str
    entry_routes: list[EntryRoute]
    income_start: RupeeRange
    income_later: RupeeRange | None
    demand: DemandLevel
    institutes: list[InstituteOut] = Field(description="Only officially listed institutes, nearest first")


class NotAFitIn(Model):
    """'This doesn't fit' button: feedback that improves future options."""

    reason: str | None = Field(None, max_length=300)

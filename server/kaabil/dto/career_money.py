"""Cost, payback and salary for a career path (`GET /careers/{career_id}/cost`) and the short summary
on each Plan my path card. Every number comes from MongoDB and the cost maths, never an LLM."""

from __future__ import annotations

from datetime import datetime

from pydantic import Field

from kaabil.shared.career_money import PAYBACK_HORIZON_MONTHS, MoneySource, RouteCost, Salary
from kaabil.shared.common import Model, Slug


class RouteCostOut(RouteCost):
    label: str = Field(description="The route's name, from the catalogue")


class CareerCostOut(Model):
    career_id: Slug
    title: str
    available: bool = Field(description="False when this path has no cost data yet (then `routes` is empty)")
    message: str | None = Field(None, description="Plain English, e.g. why there is no data yet")
    routes: list[RouteCostOut]
    salary: Salary | None = Field(None, description="Monthly pay, start and after 3 to 5 years")
    eligibility_checked_at: datetime | None = Field(
        None, description="When the Find money check used for scholarships was made; None if never"
    )
    assumptions: list[MoneySource] = Field(
        default_factory=list, description="Sources of the shared figures: fares, hostel, study days"
    )
    horizon_months: int = Field(PAYBACK_HORIZON_MONTHS, description="Payback is looked for within this")


class CostSummary(Model):
    """Net cost and payback for the route shown on a plan card."""

    career_id: Slug
    route_id: Slug
    net_low: int = Field(ge=0)
    net_high: int = Field(ge=0)
    payback_month: int | None = Field(
        None, description="At typical starting pay; None when not within 10 years or no salary data"
    )
    payback_month_low_pay: int | None = None
    has_salary: bool

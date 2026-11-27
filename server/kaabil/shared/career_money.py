"""Cost, payback and salary for career paths (docs/PLAN_NEXT.md, 4.8): the data and its types.

Seeded into MongoDB (`career_money`, `career_money_assumptions`) by `scripts/seed_career_money.py`
from `scripts/data/career_money.json`, kept apart from the career catalogue. Every figure carries its
source, the date it was checked and whether it is `official` (a notification, rule or fee schedule) or
an `estimate`. Money is whole rupees. A path or a field with no credible figure is left out, never
guessed; the cost maths (`services/cost_math.py`) then says what is missing.
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import Field, HttpUrl, model_validator

from kaabil.shared.careers import Catalogue
from kaabil.shared.common import Model, Rupees, Slug
from kaabil.shared.domain import CourseLevel

Basis = Literal["official", "estimate"]

MoneyWhere = Literal["home", "local", "online", "distance", "district", "city"]
"""Where the student lives while studying, for travel or hostel: `district` means a daily bus to the
district town, `city` a hostel; the others cost nothing extra."""

Per = Literal["total", "year", "month"]


class MoneySource(Model):
    name: str = Field(min_length=1, max_length=160)
    url: HttpUrl
    checked: date = Field(description="When we read it, or the page's own date")
    basis: Basis
    note: str | None = Field(None, max_length=400)


class Figure(Model):
    """An amount as a range, with its source. `per` says whether it is for the whole route,
    a year or a month."""

    low: Rupees
    high: Rupees
    per: Per = "total"
    source: MoneySource

    @model_validator(mode="after")
    def _low_first(self) -> Figure:
        if self.low > self.high:
            raise ValueError("low must not be above high")
        return self


class Stipend(Model):
    """Paid while training (an apprenticeship, articleship or officer training)."""

    monthly: Figure
    months: int = Field(ge=1, le=60)

    @model_validator(mode="after")
    def _monthly(self) -> Stipend:
        if self.monthly.per != "month":
            raise ValueError("a stipend is per month")
        return self


class RouteMoney(Model):
    route_id: Slug
    months: int = Field(ge=0, le=120, description="Months of study or training before paid work")
    months_source: MoneySource
    where: MoneyWhere
    course_level: CourseLevel | None = Field(
        None, description="For matching scholarships; None for an exam or a job with no course"
    )
    technical: bool = Field(False, description="An AICTE-approved technical course")
    fees: Figure | None = None
    exams: Figure | None = None
    materials: Figure | None = None
    stipend: Stipend | None = None
    note: str | None = Field(None, max_length=400)

    @model_validator(mode="after")
    def _totals(self) -> RouteMoney:
        for name in ("exams", "materials"):
            figure: Figure | None = getattr(self, name)
            if figure is not None and figure.per == "month":
                raise ValueError(f"{name} is a total or a yearly amount")
        return self


class SalaryRange(Model):
    """Monthly pay. Several sources when it is worked out, e.g. basic pay plus dearness allowance."""

    low: Rupees
    high: Rupees
    sources: list[MoneySource] = Field(min_length=1, max_length=4)

    @model_validator(mode="after")
    def _low_first(self) -> SalaryRange:
        if self.low > self.high or self.low == 0:
            raise ValueError("salary needs 0 < low <= high")
        return self


class Salary(Model):
    """Monthly pay at the start and after 3 to 5 years."""

    start: SalaryRange
    later: SalaryRange | None = Field(None, description="After 3 to 5 years")
    note: str | None = Field(None, max_length=400)


class CareerMoney(Model):
    career_id: Slug
    salary: Salary | None = None
    routes: list[RouteMoney] = Field(min_length=1)

    def route(self, route_id: str) -> RouteMoney | None:
        return next((r for r in self.routes if r.route_id == route_id), None)


class Value(Model):
    value: int = Field(gt=0)
    source: MoneySource


class SchemeTerms(Model):
    """What the scheme catalogue does not say in numbers: how many years it pays and whether only
    technical courses count. Quoted from the scheme's official text."""

    max_years: int = Field(ge=1, le=6)
    technical_only: bool = False
    source: MoneySource


class Assumptions(Model):
    study_days_per_month: Value
    bus_fare_per_stage: Value
    bus_stage_km: Value
    district_km_one_way: Value
    hostel_per_month: Figure

    @model_validator(mode="after")
    def _hostel_monthly(self) -> Assumptions:
        if self.hostel_per_month.per != "month":
            raise ValueError("hostel_per_month is per month")
        return self

    def travel_per_month(self) -> int:
        stages = -(-self.district_km_one_way.value // self.bus_stage_km.value)
        return stages * self.bus_fare_per_stage.value * 2 * self.study_days_per_month.value


class CareerMoneyCatalogue(Model):
    version: int = Field(ge=1)
    updated: str = Field(max_length=20)
    assumptions: Assumptions
    schemes: dict[Slug, SchemeTerms] = Field(default_factory=dict)
    careers: list[CareerMoney] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique(self) -> CareerMoneyCatalogue:
        ids = [c.career_id for c in self.careers]
        if len(ids) != len(set(ids)):
            raise ValueError("a career appears twice")
        for career in self.careers:
            routes = [r.route_id for r in career.routes]
            if len(routes) != len(set(routes)):
                raise ValueError(f"{career.career_id}: a route appears twice")
        return self

    def unknown_ids(self, catalogue: Catalogue) -> list[str]:
        """Career or route ids here that the career catalogue does not have."""
        known = {c.id: {r.id for r in c.routes} for c in catalogue.careers}
        bad = []
        for career in self.careers:
            if career.career_id not in known:
                bad.append(career.career_id)
                continue
            bad += [
                f"{career.career_id}.{r.route_id}"
                for r in career.routes
                if r.route_id not in known[career.career_id]
            ]
        return bad


# ---------------------------------------------------------------- what the cost maths returns

PAYBACK_HORIZON_MONTHS = 120
"""Payback is looked for within 10 years of starting work."""

SchemeCount = Literal["counted", "need_checking", "not_counted"]


class CostPart(Model):
    """One part of the cost (or money coming in), as a range with every source used."""

    low: Rupees
    high: Rupees
    sources: list[MoneySource] = Field(default_factory=list)
    note: str | None = Field(None, max_length=400)


class SchemeShare(Model):
    scheme_id: Slug
    name: str = Field(description="The official name, never translated")
    status: SchemeCount = Field(
        description="counted: eligible, subtracted; need_checking: shown apart; not_counted: why not"
    )
    per_year: Rupees = Field(description="The lowest amount the scheme names, per year")
    years: int = Field(ge=0)
    rupees: Rupees = Field(description="What is subtracted from the cost (0 unless counted)")
    reason: str = Field(max_length=300)
    sources: list[MoneySource] = Field(default_factory=list)


class Payback(Model):
    pay: Rupees = Field(description="Monthly starting pay used")
    month: int | None = Field(
        description="Months after starting work until earnings cover the net cost; 0 when nothing "
        "is owed; None when not within 10 years"
    )


class RouteCost(Model):
    route_id: Slug
    months: int
    where: MoneyWhere
    fees: CostPart
    exams: CostPart
    materials: CostPart
    living: CostPart = Field(description="Daily travel or hostel over the months of study")
    stipend: CostPart = Field(description="Paid to the student while training")
    scholarships: Rupees = Field(description="Counted schemes only; need_checking ones are not in it")
    schemes: list[SchemeShare]
    cost_low: Rupees
    cost_high: Rupees
    net_low: Rupees = Field(description="cost - scholarships - stipend, never below 0")
    net_high: Rupees
    payback_low_pay: Payback | None = Field(None, description="None without salary data")
    payback_typical_pay: Payback | None = None
    missing: list[str] = Field(default_factory=list, description="Parts with no sourced figure yet")
    note: str | None = None

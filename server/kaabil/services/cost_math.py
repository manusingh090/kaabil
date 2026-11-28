"""The cost, payback and salary maths for one career route. Code only, no LLM, no database.

cost        = fees + exams + materials + travel or hostel over the months of study
scholarships = schemes the student's latest check found eligible and that pay for this route's course
               level, at the lowest amount the scheme names, times the years that apply.
               "Not sure" schemes and those needing a teacher check are shown apart, not subtracted.
net cost    = cost - scholarships - stipend (never below 0; the parts are returned as they are)
payback     = the first month after starting work when earnings since then cover the net cost,
              at the low and the typical (midpoint) starting pay; None when not within 10 years.

The net cost range pairs the cheapest case with the most money coming in (net_low) and the dearest
with the least (net_high). Payback is measured against net_high and the starting pay only (no rises),
so it never promises more than the sources support.
"""

from __future__ import annotations

from kaabil.shared.career_money import (
    PAYBACK_HORIZON_MONTHS,
    Assumptions,
    CostPart,
    Figure,
    Payback,
    RouteCost,
    RouteMoney,
    Salary,
    SchemeCount,
    SchemeShare,
    SchemeTerms,
)
from kaabil.shared.domain import SchemeResult
from kaabil.shared.schemes import SchemeEntry


def _over(amount: int, per: str, months: int) -> int:
    """An amount for the whole route: a yearly or monthly figure is scaled to the months."""
    if per == "month":
        return amount * months
    if per == "year":
        return (amount * months + 6) // 12
    return amount


def _part(figure: Figure | None, months: int) -> CostPart:
    if figure is None:
        return CostPart(low=0, high=0)
    return CostPart(
        low=_over(figure.low, figure.per, months),
        high=_over(figure.high, figure.per, months),
        sources=[figure.source],
        note=figure.source.note,
    )


def living(route: RouteMoney, assumptions: Assumptions) -> CostPart:
    """Daily bus fare to the district town, or a hostel in the city, over the months of study."""
    months = route.months
    if route.where == "district":
        per_month = assumptions.travel_per_month()
        a = assumptions
        return CostPart(
            low=per_month * months,
            high=per_month * months,
            sources=[
                a.bus_fare_per_stage.source,
                a.bus_stage_km.source,
                a.district_km_one_way.source,
                a.study_days_per_month.source,
            ],
            note=(
                f"Bus to the district town: {a.district_km_one_way.value} km each way, "
                f"{a.study_days_per_month.value} days a month"
            ),
        )
    if route.where == "city":
        return _part(assumptions.hostel_per_month, months)
    return CostPart(low=0, high=0, note="Studied from home: no travel or hostel counted")


def _course_levels(entry: SchemeEntry) -> set[str] | None:
    """The course levels a scheme's own rules allow; None when no rule names one."""
    for criterion in entry.criteria:
        rule = criterion.rule
        if rule is None or rule.key != "course_level":
            continue
        if rule.op == "==":
            return {str(rule.value)}
        if rule.op == "in" and isinstance(rule.value, list):
            return {str(v) for v in rule.value}
    return None


def _per_year(entry: SchemeEntry) -> int | None:
    """The lowest yearly amount the scheme names (a monthly one times 12); None if it names none."""
    yearly = [
        a.rupees * 12 if a.period == "month" else a.rupees for a in entry.amounts if a.period != "one_time"
    ]
    return min(yearly) if yearly else None


def scheme_shares(
    route: RouteMoney,
    results: list[SchemeResult],
    schemes: dict[str, SchemeEntry],
    terms: dict[str, SchemeTerms],
) -> list[SchemeShare]:
    """What each scheme in the student's latest check is worth on this route. Schemes the student is
    not eligible for, or that do not pay for this kind of course, are left out."""
    if route.course_level is None:
        return []  # an exam or a job: no course for a scholarship to pay for
    shares = []
    for result in results:
        if result.status == "not_eligible":
            continue
        share = _share(route, result, schemes.get(result.scheme_id), terms.get(result.scheme_id))
        if share is not None:
            shares.append(share)
    return shares


def _share(
    route: RouteMoney, result: SchemeResult, entry: SchemeEntry | None, term: SchemeTerms | None
) -> SchemeShare | None:
    def share(
        status: SchemeCount, reason: str, per_year: int = 0, years: int = 0, rupees: int = 0
    ) -> SchemeShare:
        return SchemeShare(
            scheme_id=result.scheme_id,
            name=entry.name if entry else result.scheme_name,
            status=status,
            per_year=per_year,
            years=years,
            rupees=rupees,
            reason=reason,
            sources=[term.source] if term else [],
        )

    if entry is None:
        return share("not_counted", "This scheme is no longer in the catalogue")
    levels = _course_levels(entry)
    if levels is not None and route.course_level not in levels:
        return None
    if term is not None and term.technical_only and not route.technical:
        return None
    per_year = _per_year(entry)
    if per_year is None:
        return share("not_counted", "Pays part of the fees; the amount depends on the college")
    if term is None:
        return share("not_counted", "How many years it pays is not checked yet", per_year)
    years = min(term.max_years, -(-route.months // 12))
    if result.status == "not_sure" or result.needs_teacher_check:
        return share("need_checking", "Some rules still need checking", per_year, years)
    return share("counted", "You look eligible", per_year, years, per_year * years)


def payback(net: int, pay: int) -> Payback:
    if net <= 0:
        return Payback(pay=pay, month=0)
    month = -(-net // pay)
    return Payback(pay=pay, month=month if month <= PAYBACK_HORIZON_MONTHS else None)


def route_cost(
    route: RouteMoney,
    assumptions: Assumptions,
    salary: Salary | None,
    results: list[SchemeResult],
    schemes: dict[str, SchemeEntry],
    terms: dict[str, SchemeTerms],
) -> RouteCost:
    months = route.months
    fees = _part(route.fees, months)
    exams = _part(route.exams, months)
    materials = _part(route.materials, months)
    live = living(route, assumptions)
    stipend = (
        CostPart(
            low=route.stipend.monthly.low * route.stipend.months,
            high=route.stipend.monthly.high * route.stipend.months,
            sources=[route.stipend.monthly.source],
            note=route.stipend.monthly.source.note,
        )
        if route.stipend
        else CostPart(low=0, high=0)
    )
    shares = scheme_shares(route, results, schemes, terms)
    scholarships = sum(s.rupees for s in shares if s.status == "counted")
    cost_low = fees.low + exams.low + materials.low + live.low
    cost_high = fees.high + exams.high + materials.high + live.high
    net_low = max(0, cost_low - scholarships - stipend.high)
    net_high = max(0, cost_high - scholarships - stipend.low)
    missing = [name for name in ("fees", "exams", "materials") if getattr(route, name) is None]
    low_pay = typical_pay = None
    if salary is None:
        missing.append("salary")
    else:
        low_pay = payback(net_high, salary.start.low)
        typical_pay = payback(net_high, (salary.start.low + salary.start.high) // 2)
    return RouteCost(
        route_id=route.route_id,
        months=months,
        where=route.where,
        fees=fees,
        exams=exams,
        materials=materials,
        living=live,
        stipend=stipend,
        scholarships=scholarships,
        schemes=shares,
        cost_low=cost_low,
        cost_high=cost_high,
        net_low=net_low,
        net_high=net_high,
        payback_low_pay=low_pay,
        payback_typical_pay=typical_pay,
        missing=missing,
        note=route.note,
    )

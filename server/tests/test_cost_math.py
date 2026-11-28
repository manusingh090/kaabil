"""The cost, scholarship, net cost and payback maths (services/cost_math.py), with hand-worked numbers."""

from __future__ import annotations

from typing import Any

import pytest

from kaabil.services.cost_math import payback, route_cost, scheme_shares
from kaabil.shared.career_money import (
    Assumptions,
    Figure,
    MoneySource,
    RouteMoney,
    Salary,
    SalaryRange,
    SchemeTerms,
    Stipend,
    Value,
)
from kaabil.shared.domain import SchemeResult
from kaabil.shared.schemes import SchemeEntry
from scripts.seed_schemes import read_schemes

SRC = MoneySource.model_validate(
    {"name": "test", "url": "https://example.gov.in/a", "checked": "2026-11-27", "basis": "official"}
)


def fig(low: int, high: int, per: str = "total") -> Figure:
    return Figure.model_validate({"low": low, "high": high, "per": per, "source": SRC.model_dump()})


ASSUME = Assumptions(
    study_days_per_month=Value(value=15, source=SRC),
    bus_fare_per_stage=Value(value=11, source=SRC),
    bus_stage_km=Value(value=6, source=SRC),
    district_km_one_way=Value(value=30, source=SRC),
    hostel_per_month=fig(4000, 5000, "month"),
)
SALARY = Salary(start=SalaryRange(low=20000, high=30000, sources=[SRC]))
SCHEMES: dict[str, SchemeEntry] = {s.id: s for s in read_schemes().schemes}
TERMS = {
    "pm_usp_csss": SchemeTerms(max_years=3, source=SRC),
    "aicte_pragati_degree": SchemeTerms(max_years=3, technical_only=True, source=SRC),
}


def route(**kw: Any) -> RouteMoney:
    base: dict[str, Any] = {"route_id": "r", "months": 24, "months_source": SRC, "where": "home"}
    return RouteMoney.model_validate(base | kw)


def result(scheme_id: str, status: str = "eligible", teacher: bool = False) -> SchemeResult:
    entry = SCHEMES[scheme_id]
    return SchemeResult.model_validate(
        {
            "scheme_id": scheme_id,
            "scheme_name": entry.name,
            "status": status,
            "needs_teacher_check": teacher,
            "criteria": [],
            "amounts": [a.model_dump() for a in entry.amounts],
            "deadline": entry.deadline.model_dump(),
            "deadline_passed": False,
            "apply_url": str(entry.apply_url),
            "rule_version": 1,
        }
    )


def test_travel_per_month_from_the_assumptions() -> None:
    # 30 km = 5 stages of 6 km at ₹11, there and back, 15 days a month
    assert ASSUME.travel_per_month() == 5 * 11 * 2 * 15 == 1650


def test_cost_adds_fees_exams_materials_and_travel() -> None:
    r = route(
        where="district",
        fees=fig(1000, 1200, "year"),
        exams=fig(500, 500),
        materials=fig(2000, 3000),
    )
    c = route_cost(r, ASSUME, SALARY, [], SCHEMES, TERMS)
    assert (c.fees.low, c.fees.high) == (2000, 2400), "a yearly fee over 24 months"
    assert c.living.low == c.living.high == 1650 * 24
    assert c.cost_low == 2000 + 500 + 2000 + 39600
    assert c.cost_high == 2400 + 500 + 3000 + 39600
    assert c.missing == []
    assert SRC in c.fees.sources and c.living.sources


def test_city_counts_a_hostel_and_home_counts_nothing() -> None:
    city = route_cost(route(where="city", months=12), ASSUME, SALARY, [], SCHEMES, TERMS)
    assert (city.living.low, city.living.high) == (48000, 60000)
    home = route_cost(route(where="home"), ASSUME, SALARY, [], SCHEMES, TERMS)
    assert home.living.low == home.living.high == 0
    assert home.missing == ["fees", "exams", "materials"]


def test_net_cost_subtracts_stipend_and_never_goes_below_zero() -> None:
    r = route(
        fees=fig(10000, 20000),
        stipend=Stipend(monthly=fig(1000, 2000, "month"), months=12),
    )
    c = route_cost(r, ASSUME, SALARY, [], SCHEMES, TERMS)
    assert (c.stipend.low, c.stipend.high) == (12000, 24000)
    assert c.net_low == 0, "10,000 - 24,000 is clamped at 0"
    assert c.net_high == 20000 - 12000
    assert (c.cost_low, c.cost_high) == (10000, 20000), "the raw parts stay as they are"


def test_payback_months_at_low_and_typical_pay() -> None:
    c = route_cost(route(fees=fig(50000, 100000)), ASSUME, SALARY, [], SCHEMES, TERMS)
    assert c.payback_low_pay is not None and c.payback_typical_pay is not None
    assert (c.payback_low_pay.pay, c.payback_low_pay.month) == (20000, 5), "100,000 / 20,000"
    assert (c.payback_typical_pay.pay, c.payback_typical_pay.month) == (25000, 4), "100,000 / 25,000"


@pytest.mark.parametrize(
    ("net", "pay", "month"),
    [(0, 10000, 0), (1, 10000, 1), (10000, 10000, 1), (10001, 10000, 2), (1_200_000, 10000, 120)],
)
def test_payback_first_month_covering_the_cost(net: int, pay: int, month: int) -> None:
    assert payback(net, pay).month == month


def test_payback_beyond_ten_years_is_none() -> None:
    assert payback(1_200_001, 10000).month is None


def test_no_salary_no_payback() -> None:
    c = route_cost(route(fees=fig(1, 1)), ASSUME, None, [], SCHEMES, TERMS)
    assert c.payback_low_pay is None and c.payback_typical_pay is None
    assert "salary" in c.missing


def test_eligible_scheme_is_counted_at_its_lowest_amount_for_the_years_that_apply() -> None:
    degree = route(course_level="ug", months=36, fees=fig(100000, 100000))
    c = route_cost(degree, ASSUME, SALARY, [result("pm_usp_csss")], SCHEMES, TERMS)
    [share] = c.schemes
    assert (share.status, share.per_year, share.years, share.rupees) == ("counted", 12000, 3, 36000)
    assert c.scholarships == 36000 and c.net_high == 100000 - 36000


def test_scheme_years_capped_by_the_route_length() -> None:
    short = route(course_level="ug", months=18)
    [share] = scheme_shares(short, [result("pm_usp_csss")], SCHEMES, TERMS)
    assert share.years == 2


def test_not_sure_and_teacher_check_are_shown_apart_not_subtracted() -> None:
    degree = route(course_level="ug", months=36, fees=fig(100000, 100000))
    for res in (result("pm_usp_csss", "not_sure"), result("pm_usp_csss", teacher=True)):
        c = route_cost(degree, ASSUME, SALARY, [res], SCHEMES, TERMS)
        assert [s.status for s in c.schemes] == ["need_checking"]
        assert c.scholarships == 0 and c.net_high == 100000


def test_schemes_that_do_not_fit_the_route_are_left_out() -> None:
    eligible = [result("pm_usp_csss"), result("aicte_pragati_degree"), result("aicte_pragati_diploma")]
    assert scheme_shares(route(course_level=None), eligible, SCHEMES, TERMS) == [], "an exam: no course"
    iti = scheme_shares(route(course_level="iti"), eligible, SCHEMES, TERMS)
    assert iti == [], "no scheme here pays for an ITI"
    plain_degree = scheme_shares(route(course_level="ug"), eligible, SCHEMES, TERMS)
    assert [s.scheme_id for s in plain_degree] == ["pm_usp_csss"], "Pragati needs a technical course"
    technical = scheme_shares(route(course_level="ug", technical=True), eligible, SCHEMES, TERMS)
    assert {s.scheme_id for s in technical} == {"pm_usp_csss", "aicte_pragati_degree"}
    no = [result("pm_usp_csss", "not_eligible")]
    assert scheme_shares(route(course_level="ug"), no, SCHEMES, TERMS) == []


def test_fee_share_scheme_and_unchecked_years_are_not_counted() -> None:
    degree = route(course_level="ug")
    shahu, diploma = result("mh_rajarshi_shahu_fee"), result("aicte_pragati_diploma")
    [fee_share] = scheme_shares(degree, [shahu], SCHEMES, TERMS)
    assert (fee_share.status, fee_share.rupees) == ("not_counted", 0)
    [no_terms] = scheme_shares(route(course_level="diploma", technical=True), [diploma], SCHEMES, TERMS)
    assert (no_terms.status, no_terms.per_year, no_terms.rupees) == ("not_counted", 50000, 0)


def test_ranges_must_run_low_to_high() -> None:
    with pytest.raises(ValueError):
        fig(2, 1)
    with pytest.raises(ValueError):
        SalaryRange(low=0, high=10, sources=[SRC])

"""Career entry rules on the real catalogue, without any model."""

from __future__ import annotations

import asyncio

import pytest

from kaabil.integrations.agents.career_rules import check, evaluate, situation
from kaabil.shared.careers import CareerEntry
from kaabil.shared.domain import Studies
from scripts.seed_careers import read_catalogue

CAREERS = {c.id: c for c in read_catalogue().careers}


def career(cid: str) -> CareerEntry:
    return CAREERS[cid]


def test_catalogue_is_balanced() -> None:
    assert len(CAREERS) == 59
    assert sum(1 for c in CAREERS.values() if c.stem) == 13
    with_degree = [c for c in CAREERS.values() if any(r.from_ == "graduate" for r in c.routes)]
    assert len(with_degree) >= 25, "graduates (the demo's students) need their own routes"
    assert all(c.sources for c in CAREERS.values()), "every path says where its facts come from"


def test_a_commerce_graduate_sees_degree_routes_and_age_limits() -> None:
    rahul = situation(
        Studies(
            course_level="ug", course_name="B.Com", year_of_study=2, district="Satara", state="Maharashtra"
        ),
        {"age": 19, "can_relocate": "district"},
    )
    for cid in ("bank_po", "ssc_cgl", "upsc_civil_services", "graduate_apprentice", "company_secretary"):
        ev = evaluate(career(cid), rahul)
        assert ev.eligible and ev.check is not None and ev.check.status == "after_current", cid
    # Officer entry for unmarried graduates ends at 24: a 26-year-old graduate is told why.
    older = situation(Studies(course_level="pg"), {"age": 26})
    cds = check(career("defence_officer").route("cds_ima"), older)  # type: ignore[arg-type]
    assert cds.status == "blocked" and "age limit is 24" in cds.reasons[0]
    afcat = check(career("defence_officer").route("afcat_ground"), older)  # type: ignore[arg-type]
    assert afcat.status == "now", "the Air Force ground duty entry still allows 26"


def test_school_class_and_years() -> None:
    s = situation(Studies(course_level="school", class_level=11), {"school_stream": "commerce"})
    assert (s.completed, s.current, s.years_to_next, s.stream) == (10, "class_11", 2, "commerce")
    s9 = situation(Studies(course_level="school", class_level=9), {})
    assert (s9.completed, s9.current, s9.years_to_next) == (8, "class_9", 2)


def test_degree_student_is_not_read_as_a_school_class() -> None:
    # The prototype once read "B.A. 2nd year" as Class 2; structured facts make that impossible.
    s = situation(Studies(course_level="ug", course_name="B.A.", year_of_study=2), {})
    assert (s.completed, s.current, s.years_to_next, s.stream) == (12, "graduate", 2, "arts")
    bank = check(career("bank_clerk").routes[0], s)
    assert bank.status == "after_current" and bank.reasons == ["after you finish your degree"]


def test_commerce_stream_blocks_biology_routes() -> None:
    s = situation(Studies(course_level="school", class_level=12), {"school_stream": "commerce"})
    assert not evaluate(career("pharmacist"), s).eligible
    nurse = evaluate(career("nurse"), s)
    assert nurse.eligible and nurse.route is not None and nurse.route.id == "anm"  # ANM needs any Class 12
    assert evaluate(career("accountant"), s).eligible


def test_class_9_is_told_which_stream_to_choose() -> None:
    s = situation(Studies(course_level="school", class_level=9), {})
    c = check(career("nurse").route("bsc_nursing"), s)  # type: ignore[arg-type]
    assert c.status == "with_step"
    assert "choose Science with Biology in Class 11" in c.reasons


def test_age_limit_is_checked_when_the_student_can_apply() -> None:
    young = situation(Studies(course_level="school", class_level=10), {"age": 15})
    ssc = check(career("ssc_gd").routes[0], young)
    assert ssc.status == "after_current" and any("age limit" in w for w in ssc.watch)
    old = situation(Studies(course_level="ug", course_name="B.Com", year_of_study=3), {"age": 24})
    assert not evaluate(career("ssc_gd"), old).eligible
    assert "age limit is 23" in evaluate(career("ssc_gd"), old).why_not


def test_unknown_age_warns_instead_of_blocking() -> None:
    s = situation(Studies(course_level="ug", course_name="B.Com", year_of_study=3), {})
    c = check(career("ssc_gd").routes[0], s)
    assert c.status == "now" and any("check yours" in w for w in c.watch)


@pytest.mark.parametrize(("reach", "warned"), [("district", True), ("home", True), ("anywhere", False)])
def test_city_routes_warn_when_the_student_cannot_move(reach: str, warned: bool) -> None:
    s = situation(Studies(course_level="school", class_level=12), {"can_relocate": reach})
    c = check(career("hospitality").route("ihm"), s)  # type: ignore[arg-type]
    assert any("city" in w for w in c.watch) is warned


def test_local_only_prefers_a_near_route() -> None:
    s = situation(
        Studies(course_level="school", class_level=12),
        {"school_stream": "science_pcm", "can_relocate": "home"},
    )
    ev = evaluate(career("software_developer"), s)
    assert ev.route is not None and ev.route.where != "city"


def test_cost_watch_only_with_a_confirmed_low_income() -> None:
    route = career("lawyer").route("ballb")
    assert route is not None
    s = situation(Studies(course_level="school", class_level=12), {})
    assert not any("costly" in w for w in check(route, s).watch)
    poor = situation(Studies(course_level="school", class_level=12), {"family_income_inr_year": 120000})
    assert any("costly" in w for w in check(route, poor).watch)


def test_no_studies_known_means_a_step_first() -> None:
    s = situation(Studies(), {})
    assert not s.known_studies
    assert check(career("iti_electrician").routes[0], s).status == "with_step"
    assert check(career("small_business").routes[0], s).status == "now"


def test_a_degree_student_is_shown_degree_routes_first(monkeypatch: pytest.MonkeyPatch) -> None:
    """With every path equally close in meaning (flat vector scores, and the search returning all of
    them), the rule points decide: degree routes +2, Class 10 entry routes -1, as before vector search."""
    from kaabil.integrations.agents import career_runtime
    from kaabil.integrations.agents.career_runtime import CareerAgent

    monkeypatch.setattr(career_runtime, "SEARCH_LIMIT", len(CAREERS))
    from kaabil.shared.domain import ProfileFields
    from tests.career_fakes import RankedSearch

    rahul = situation(
        Studies(course_level="ug", course_name="B.Com", year_of_study=2, district="Satara"),
        {"age": 19, "can_relocate": "district"},
    )
    fields = ProfileFields(
        skills=["keeping shop accounts", "fixing phone screens"], goals=["a secure government job"]
    )
    agent = CareerAgent(None, None)  # type: ignore[arg-type]
    catalogue = list(CAREERS.values())
    search = RankedSearch(catalogue, flat=True)
    short = asyncio.run(agent._shortlist(search, "s", rahul, fields, set(), catalogue))
    top = [c.id for _, c, _ in short[:6]]
    assert all(c.route(r.id) for _, c, ev in short for r in ([ev.route] if ev.route else []))
    assert sum(1 for _, c, ev in short[:6] if ev.route is not None and ev.route.from_ == "graduate") >= 4, top
    assert "ssc_gd" not in top and "railway_group_d" not in top, "Class 10 entry jobs no longer lead"


def test_vector_score_leads_and_rule_points_only_reorder_close_paths() -> None:
    from kaabil.integrations.agents.career_runtime import CareerAgent
    from kaabil.shared.domain import ProfileFields
    from tests.career_fakes import RankedSearch

    rahul = situation(
        Studies(course_level="ug", course_name="B.Com", year_of_study=2, district="Satara"),
        {"age": 19, "can_relocate": "district"},
    )
    agent = CareerAgent(None, None)  # type: ignore[arg-type]
    catalogue = list(CAREERS.values())
    # Mobile repair (a Class 8 or 10 entry route: -1 for a degree student) is far closer in meaning
    # than the rest, so it still leads. Bank clerk (needs a degree: +2) is a hair less close than
    # accountant (Class 12 entry), so the degree route is nudged above it.
    scores = {"mobile_repair": 0.9, "accountant": 0.702, "bank_clerk": 0.7}
    search = RankedSearch(catalogue, scores=scores)
    fields = ProfileFields(skills=["fixing phone screens"])
    short = asyncio.run(agent._shortlist(search, "s", rahul, fields, set(), catalogue))
    ids = [c.id for _, c, _ in short]
    assert ids[0] == "mobile_repair"
    assert ids[1:3] == ["bank_clerk", "accountant"], "the degree route is nudged above the Class 12 one"
    # A clear gap in meaning (0.01, wider than the points can make up) is not overturned.
    wider = RankedSearch(catalogue, scores=scores | {"accountant": 0.71})
    short = asyncio.run(agent._shortlist(wider, "s", rahul, fields, set(), catalogue))
    assert [c.id for _, c, _ in short][1:3] == ["accountant", "bank_clerk"]


def test_search_is_filtered_to_levels_the_student_can_reach() -> None:
    from kaabil.integrations.agents.career_rules import reachable_levels

    commerce_grad = situation(Studies(course_level="ug", course_name="B.Com", year_of_study=3), {})
    levels = reachable_levels(commerce_grad)
    assert "class_12_pcb" not in levels and "class_12_science" not in levels
    assert {"any", "class_10", "class_12", "class_12_commerce", "graduate"} <= set(levels)
    # A Class 9 student has not chosen a stream: every level stays open ("with a step").
    assert len(reachable_levels(situation(Studies(course_level="school", class_level=9), {}))) == 9
    # The filter never hides a path the rules would allow.
    for c in CAREERS.values():
        if evaluate(c, commerce_grad).eligible:
            assert {r.from_ for r in c.routes} & set(levels), c.id

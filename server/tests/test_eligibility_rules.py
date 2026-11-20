"""Find money's rules engine and scheme catalogue, without any model."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest
from pydantic import ValidationError

from kaabil.integrations.agents.eligibility_rules import combine, rule_verdict, scheme_status
from kaabil.shared.common import Verdict
from kaabil.shared.schemes import HardRule, SchemeEntry
from scripts.seed_schemes import read_schemes

SCHEMES = {s.id: s for s in read_schemes().schemes}

# docs/KAABIL.md demo: B.Com year 2 by distance learning, 85th percentile, family income 3 lakh.
RAHUL: dict[str, Any] = {
    "course_level": "ug",
    "study_mode": "distance",
    "class12_percentile": 85,
    "family_income_inr_year": 300000,
    "holds_other_scholarship": False,
}


def judge(scheme: SchemeEntry, facts: dict[str, Any], ai: Verdict = "met") -> dict[str, tuple[Verdict, bool]]:
    """Every criterion as the AI ([ai]) and the rules would settle it."""
    return {c.id: combine(ai, rule_verdict(c.rule, facts) if c.rule else None) for c in scheme.criteria}


def test_catalogue_cites_official_clauses() -> None:
    assert set(SCHEMES) == {
        "pm_usp_csss",
        "mh_rajarshi_shahu_fee",
        "aicte_pragati_degree",
        "aicte_pragati_diploma",
    }
    for scheme in SCHEMES.values():
        assert scheme.checked and scheme.benefit
        for criterion in scheme.criteria:
            clause = scheme.clause(criterion.clause_id)
            assert clause is not None and clause.text and str(clause.source_url).startswith("https://")
    csss = SCHEMES["pm_usp_csss"]
    assert [a.rupees for a in csss.amounts] == [12000, 20000], "amounts come from the catalogue"
    regular = csss.clause("4.ii")
    assert regular is not None and "not correspondence or distance mode" in regular.text


def test_a_criterion_must_cite_a_real_clause_and_links_must_be_official() -> None:
    raw = SCHEMES["pm_usp_csss"].model_dump(mode="json")
    raw["criteria"][0]["clause_id"] = "99"
    with pytest.raises(ValidationError, match="unknown clause 99"):
        SchemeEntry.model_validate(raw)
    raw = SCHEMES["pm_usp_csss"].model_dump(mode="json")
    raw["apply_url"] = "https://scholarship-help.example.com"
    with pytest.raises(ValidationError, match="official"):
        SchemeEntry.model_validate(raw)


@pytest.mark.parametrize(
    ("rule", "facts", "verdict"),
    [
        (
            HardRule(key="family_income_inr_year", op="<=", value=450000),
            {"family_income_inr_year": 300000},
            "met",
        ),
        (
            HardRule(key="family_income_inr_year", op="<=", value=450000),
            {"family_income_inr_year": 450001},
            "not_met",
        ),
        (HardRule(key="family_income_inr_year", op="<=", value=450000), {}, "not_sure"),
        (HardRule(key="class12_percentile", op=">", value=80), {"class12_percentile": 80}, "not_met"),
        (HardRule(key="study_mode", op="==", value="regular"), {"study_mode": "distance"}, "not_met"),
        (
            HardRule(key="institution_type", op="in", value=["government", "aided"]),
            {"institution_type": "aided"},
            "met",
        ),
        (
            HardRule(key="holds_other_scholarship", op="==", value=False),
            {"holds_other_scholarship": False},
            "met",
        ),
        (
            HardRule(key="holds_other_scholarship", op="==", value=False),
            {"holds_other_scholarship": 0},
            "not_sure",
        ),
        (
            HardRule(key="family_income_inr_year", op="<=", value=450000),
            {"family_income_inr_year": "low"},
            "not_sure",
        ),
    ],
)
def test_hard_rules(rule: HardRule, facts: dict[str, Any], verdict: Verdict) -> None:
    assert rule_verdict(rule, facts) == verdict


def test_how_the_ai_and_the_rules_combine() -> None:
    assert combine("met", "not_met") == ("not_met", False), "a rule's no vetoes the AI"
    assert combine("met", "met") == ("met", False)
    assert combine("not_sure", "met") == ("met", False), "a checked hard limit settles it"
    assert combine("not_met", "met") == ("not_sure", True), "a disagreement goes to the teacher"
    assert combine("met", "not_sure") == ("not_sure", False), "a missing fact is never a yes"
    assert combine("not_met", None) == ("not_met", False), "no rule: the AI's reading of the clause"
    assert combine(None, None) == ("not_sure", False)
    assert scheme_status(["met", "met"]) == "eligible"
    assert scheme_status(["met", "not_sure"]) == "not_sure"
    assert scheme_status(["met", "not_met", "not_sure"]) == "not_eligible"
    assert scheme_status([]) == "not_sure"


def test_rahul_is_vetoed_by_the_regular_course_rule() -> None:
    """The AI reads marks and income as met ("likely"); the regular-course rule says no."""
    csss = judge(SCHEMES["pm_usp_csss"], RAHUL)
    assert csss["class12_top_20"] == ("met", False) and csss["income_limit"] == ("met", False)
    assert csss["regular_course"] == ("not_met", False)
    assert scheme_status(v for v, _ in csss.values()) == "not_eligible"
    regular = judge(SCHEMES["pm_usp_csss"], RAHUL | {"study_mode": "regular"})
    assert scheme_status(v for v, _ in regular.values()) == "eligible"


def test_skipped_sensitive_facts_give_not_sure_never_no() -> None:
    no_income = {k: v for k, v in RAHUL.items() if k != "family_income_inr_year"} | {"study_mode": "regular"}
    result = judge(SCHEMES["pm_usp_csss"], no_income)
    assert result["income_limit"] == ("not_sure", False)
    assert scheme_status(v for v, _ in result.values()) == "not_sure"
    pragati = judge(SCHEMES["aicte_pragati_degree"], no_income)  # gender skipped
    assert pragati["girl_student"] == ("not_sure", False)


def test_deadlines_come_from_the_catalogue() -> None:
    csss = SCHEMES["pm_usp_csss"]
    assert not csss.deadline_passed(date(2026, 11, 30))
    assert csss.deadline_passed(date(2026, 12, 1)) and csss.deadline.next_round_note
    assert not SCHEMES["mh_rajarshi_shahu_fee"].deadline_passed(date(2027, 1, 1)), "no date: never passed"

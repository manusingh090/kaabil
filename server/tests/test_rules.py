"""Rule evaluator vs rules/SPEC.md. The Dart evaluator must pass the same cases."""
import json
from pathlib import Path

import pytest

from app.services.rules import RuleError, Tri, evaluate, evaluate_rule, explain, validate_rule
from tests.conftest import NMMSS_RULE

NEEDED = ["class", "school_type", "family_income", "nmms_exam_passed"]
FULL = {"class": 10, "school_type": "government", "family_income": 180000, "nmms_exam_passed": True}


def test_nmmss_eligible_no_and_maybe():
    assert evaluate_rule(NMMSS_RULE, FULL, NEEDED).eligibility == "eligible"
    assert evaluate_rule(NMMSS_RULE, {**FULL, "family_income": 500000}, NEEDED).eligibility == "no"
    maybe = evaluate_rule(NMMSS_RULE, {k: v for k, v in FULL.items() if k != "nmms_exam_passed"}, NEEDED)
    assert (maybe.eligibility, maybe.ask_fact, maybe.missing_facts) == ("maybe", "nmms_exam_passed", ["nmms_exam_passed"])


def test_ask_fact_prefers_a_fact_that_changes_the_result():
    facts = {"class": 10, "school_type": "government"}
    result = evaluate_rule(NMMSS_RULE, facts, NEEDED)
    assert result.eligibility == "maybe"
    assert result.missing_facts == ["family_income", "nmms_exam_passed"]
    assert result.ask_fact == "family_income"  # SPEC rule 2: neither alone makes TRUE; income can make it FALSE


def test_ask_fact_skips_a_fact_in_a_dead_branch():
    rule = {"or": [{"and": [{"==": [{"var": "a"}, 1]}, {"==": [{"var": "b"}, 2]}]}, {"==": [{"var": "c"}, 3]}]}
    result = evaluate_rule(rule, {"b": 5}, ["a", "c"])
    assert result.eligibility == "maybe"
    assert result.ask_fact == "c"


def test_false_wins_over_unknown_in_and():
    assert evaluate(NMMSS_RULE, {"class": 7}) is Tri.FALSE
    assert evaluate_rule(NMMSS_RULE, {"class": 7}, NEEDED).eligibility == "no"


def test_or_true_wins_over_unknown():
    rule = {"or": [{"==": [{"var": "x"}, 1]}, {"==": [{"var": "y"}, 2]}]}
    assert evaluate(rule, {"y": 2}) is Tri.TRUE
    assert evaluate(rule, {"y": 3}) is Tri.UNKNOWN


def test_not_keeps_unknown():
    assert evaluate({"!": [{"var": "x"}]}, {}) is Tri.UNKNOWN
    assert evaluate({"!": {"var": "x"}}, {"x": False}) is Tri.TRUE


@pytest.mark.parametrize("rule,facts,expected", [
    ({"==": [{"var": "c"}, 10]}, {"c": "10"}, Tri.FALSE),
    ({"==": [{"var": "b"}, 1]}, {"b": True}, Tri.FALSE),
    ({"!=": [{"var": "b"}, 1]}, {"b": True}, Tri.TRUE),
    ({"<": [{"var": "n"}, 5]}, {"n": "3"}, Tri.FALSE),
    ({"<=": [{"var": "n"}, 5]}, {"n": 5.0}, Tri.TRUE),
    ({"in": [{"var": "s"}, "government aided"]}, {"s": "aided"}, Tri.TRUE),
    ({"in": [{"var": "n"}, [9, 10]]}, {"n": True}, Tri.FALSE),
    ({"==": [{"var": "x"}, 1]}, {"x": None}, Tri.UNKNOWN),
    ({"==": [{"var": ["x", 1]}, 1]}, {}, Tri.TRUE),
    ({"==": [{"var": "a.b"}, 2]}, {"a": {"b": 2}}, Tri.TRUE),
    ({"and": [{"var": "flag"}]}, {"flag": "0"}, Tri.TRUE),
    ({"and": [{"var": "flag"}]}, {"flag": 0}, Tri.FALSE),
])
def test_strict_semantics(rule, facts, expected):
    assert evaluate(rule, facts) is expected


@pytest.mark.parametrize("bad", [
    {"some": [1, 2]},
    {"==": [1]},
    {"!": [1, 2]},
    {"var": ""},
    {"==": [1, 2], "!=": [1, 2]},
    {"and": []},
])
def test_invalid_rules_are_rejected(bad):
    with pytest.raises(RuleError):
        validate_rule(bad)


def test_explain_gives_one_line_per_condition():
    lines = explain(NMMSS_RULE, {"class": 10, "school_type": "private"})
    assert [l.result for l in lines] == [Tri.TRUE, Tri.FALSE, Tri.UNKNOWN, Tri.UNKNOWN]
    assert lines[0].text == "class is one of 9, 10, 11, 12"
    assert lines[2].facts == ["family_income"]


GOLD = Path(__file__).resolve().parents[2] / "data"


def _vectors(name):
    path = GOLD / name
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    return data or [pytest.param(None, marks=pytest.mark.skip(reason=f"data/{name} is empty (workstream E, day 1-2)"))]


@pytest.mark.parametrize("case", _vectors("gold_profiles.json"))
def test_gold_profiles(case):
    """Each case: {"facts": {...}, "expected": {"<scheme_id>": "eligible|maybe|no"}} against data/schemes.json."""
    schemes = {s["id"]: s for s in json.loads((GOLD / "schemes.json").read_text(encoding="utf-8"))}
    for scheme_id, expected in case["expected"].items():
        s = schemes[scheme_id]
        assert evaluate_rule(s["rule"], case["facts"], s.get("facts_needed", [])).eligibility == expected, scheme_id


@pytest.mark.parametrize("case", _vectors("maybe_cases.json"))
def test_maybe_cases(case):
    """Each case: {"scheme_id": "...", "facts": {...}, "ask_fact": "..."}."""
    schemes = {s["id"]: s for s in json.loads((GOLD / "schemes.json").read_text(encoding="utf-8"))}
    s = schemes[case["scheme_id"]]
    result = evaluate_rule(s["rule"], case["facts"], s.get("facts_needed", []))
    assert (result.eligibility, result.ask_fact) == ("maybe", case["ask_fact"])

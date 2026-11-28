"""The rules engine for Find money: hard limits checked in code, no LLM (docs/KAABIL.md, section 4).

The AI judges every criterion from the scheme's official clause. A rule then checks the hard limit on
the student's confirmed facts and decides:

- rule "not met"  -> the criterion is not met, whatever the AI said (veto)
- rule "met", AI "not met" -> they disagree: "not sure", and a person (the mentor) checks it
- rule "not sure" (the fact is unknown or skipped) -> "not sure"; a missing fact never becomes a "no"
- no rule         -> the AI's verdict stands

A scheme is "not eligible" when any criterion is not met, "eligible" when every one is met, and
"not sure" otherwise. Never "you will get it".
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from kaabil.shared.common import EligibilityStatus, Verdict
from kaabil.shared.domain import FactValue
from kaabil.shared.schemes import HardRule


def _same_type(a: FactValue, b: FactValue) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool)  # True is not the number 1 here
    if isinstance(a, (int, float)) or isinstance(b, (int, float)):
        return isinstance(a, (int, float)) and isinstance(b, (int, float))
    return isinstance(a, str) and isinstance(b, str)


def rule_verdict(rule: HardRule, facts: Mapping[str, FactValue]) -> Verdict:
    """Check one hard limit on the confirmed facts."""
    if rule.key not in facts:
        return "not_sure"
    have = facts[rule.key]
    if rule.op in ("in", "not_in"):
        options = rule.value if isinstance(rule.value, list) else [rule.value]
        if not all(_same_type(have, o) for o in options):
            return "not_sure"
        inside = have in options
        return "met" if inside == (rule.op == "in") else "not_met"
    want = rule.value
    assert not isinstance(want, list)
    if not _same_type(have, want):
        return "not_sure"
    if rule.op in ("==", "!="):
        return "met" if (have == want) == (rule.op == "==") else "not_met"
    if isinstance(have, (str, bool)) or isinstance(want, (str, bool)):
        return "not_sure"  # an order on text or yes/no makes no sense
    ok = {"<=": have <= want, ">=": have >= want, "<": have < want, ">": have > want}[rule.op]
    return "met" if ok else "not_met"


def combine(ai: Verdict | None, rule: Verdict | None) -> tuple[Verdict, bool]:
    """The final verdict for one criterion, and whether a teacher must check it."""
    if rule is None:
        return (ai or "not_sure"), False
    if rule == "not_met":
        return "not_met", False  # the rule vetoes
    if rule == "not_sure":
        return "not_sure", False
    if ai == "not_met":
        return "not_sure", True  # the rule passes but the AI read the clause otherwise
    return "met", False


def scheme_status(finals: Iterable[Verdict]) -> EligibilityStatus:
    verdicts = list(finals)
    if any(v == "not_met" for v in verdicts):
        return "not_eligible"
    if verdicts and all(v == "met" for v in verdicts):
        return "eligible"
    return "not_sure"

"""Three-valued JSON Logic evaluator. Spec: rules/SPEC.md.

Must match packages/kaabil_core/lib/rules.dart on every test vector. Pure functions, no I/O.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Tri(Enum):
    TRUE = "true"
    FALSE = "false"
    UNKNOWN = "unknown"


class RuleError(ValueError):
    """The rule uses an unsupported operator or has the wrong shape."""


OPERATORS = frozenset({"var", "and", "or", "!", "==", "!=", "<", "<=", ">", ">=", "in"})
_COMPARISONS = frozenset({"==", "!=", "<", "<=", ">", ">=", "in"})


class _Unknown:
    __slots__ = ()

    def __repr__(self) -> str:  # pragma: no cover
        return "UNKNOWN"


UNK = _Unknown()
_MISSING = object()


# ---------------------------------------------------------------- validation and helpers

def _args(raw: Any) -> list:
    return raw if isinstance(raw, list) else [raw]


def _split(node: dict) -> tuple[str, list]:
    if len(node) != 1:
        raise RuleError(f"rule node must have exactly one operator, got {list(node)}")
    ((op, raw),) = node.items()
    if op not in OPERATORS:
        raise RuleError(f"unsupported operator {op!r}")
    return op, _args(raw)


def validate_rule(node: Any) -> None:
    """Raise RuleError if the rule uses anything outside the spec. Literals are always valid."""
    if isinstance(node, list):
        for item in node:
            validate_rule(item)
        return
    if not isinstance(node, dict):
        return
    op, args = _split(node)
    if op == "var":
        if not args or not isinstance(args[0], str) or not args[0] or len(args) > 2:
            raise RuleError('var takes a non-empty name and an optional default: {"var": "x"} or {"var": ["x", d]}')
        return
    if op == "!" and len(args) != 1:
        raise RuleError("! takes exactly one argument")
    if op in _COMPARISONS and len(args) != 2:
        raise RuleError(f"{op} takes exactly two arguments")
    if op in ("and", "or") and not args:
        raise RuleError(f"{op} needs at least one argument")
    for arg in args:
        validate_rule(arg)


def _lookup(facts: dict, path: str) -> Any:
    current: Any = facts
    for part in path.split("."):
        if not isinstance(current, dict) or part not in current:
            return _MISSING
        current = current[part]
    return _MISSING if current is None else current


def _set_path(facts: dict, path: str, value: Any) -> dict:
    out = json.loads(json.dumps(facts, default=str))
    current = out
    parts = path.split(".")
    for part in parts[:-1]:
        nxt = current.get(part)
        if not isinstance(nxt, dict):
            nxt = {}
            current[part] = nxt
        current = nxt
    current[parts[-1]] = value
    return out


def _kind(value: Any) -> str:
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, (int, float)):
        return "num"
    if isinstance(value, str):
        return "str"
    if value is None:
        return "null"
    if isinstance(value, list):
        return "list"
    return "obj"


def _strict_eq(a: Any, b: Any) -> bool:
    """No type coercion: "10" != 10 and True != 1."""
    return _kind(a) == _kind(b) and a == b


def _truthy(value: Any) -> Tri:
    if isinstance(value, Tri):
        return value
    if value is UNK:
        return Tri.UNKNOWN
    if isinstance(value, list):
        return Tri.TRUE if value else Tri.FALSE
    return Tri.TRUE if value not in (None, False, 0, "") or value == "0" else Tri.FALSE


def _as_value(value: Any) -> Any:
    if value is Tri.TRUE:
        return True
    if value is Tri.FALSE:
        return False
    if value is Tri.UNKNOWN:
        return UNK
    return value


def _compare(op: str, a: Any, b: Any) -> Tri:
    if op == "in":
        if isinstance(b, list):
            if any(x is not UNK and _strict_eq(a, x) for x in b):
                return Tri.TRUE
            return Tri.UNKNOWN if any(x is UNK for x in b) else Tri.FALSE
        if isinstance(a, str) and isinstance(b, str):
            return Tri.TRUE if a in b else Tri.FALSE
        return Tri.FALSE
    if op == "==":
        return Tri.TRUE if _strict_eq(a, b) else Tri.FALSE
    if op == "!=":
        return Tri.FALSE if _strict_eq(a, b) else Tri.TRUE
    ka, kb = _kind(a), _kind(b)
    if ka != kb or ka not in ("num", "str"):
        return Tri.FALSE
    result = {"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[op]
    return Tri.TRUE if result else Tri.FALSE


# ---------------------------------------------------------------- evaluation

def _eval(node: Any, facts: dict) -> Any:
    if isinstance(node, list):
        return [_as_value(_eval(item, facts)) for item in node]
    if not isinstance(node, dict):
        return node
    op, args = _split(node)
    if op == "var":
        value = _lookup(facts, args[0])
        if value is _MISSING:
            return args[1] if len(args) > 1 else UNK
        return value
    if op == "and":
        values = [_truthy(_eval(a, facts)) for a in args]
        if Tri.FALSE in values:
            return Tri.FALSE
        return Tri.UNKNOWN if Tri.UNKNOWN in values else Tri.TRUE
    if op == "or":
        values = [_truthy(_eval(a, facts)) for a in args]
        if Tri.TRUE in values:
            return Tri.TRUE
        return Tri.UNKNOWN if Tri.UNKNOWN in values else Tri.FALSE
    if op == "!":
        value = _truthy(_eval(args[0], facts))
        return {Tri.TRUE: Tri.FALSE, Tri.FALSE: Tri.TRUE, Tri.UNKNOWN: Tri.UNKNOWN}[value]
    left, right = (_as_value(_eval(a, facts)) for a in args)
    if left is UNK or right is UNK:
        return Tri.UNKNOWN
    return _compare(op, left, right)


def evaluate(rule: dict, facts: dict) -> Tri:
    validate_rule(rule)
    return _truthy(_eval(rule, facts or {}))


# ---------------------------------------------------------------- "maybe" and the one question to ask

def referenced_vars(node: Any) -> list[str]:
    """Var names in order of first appearance."""
    seen: list[str] = []

    def walk(n: Any) -> None:
        if isinstance(n, list):
            for item in n:
                walk(item)
        elif isinstance(n, dict):
            op, args = _split(n)
            if op == "var":
                if args[0] not in seen:
                    seen.append(args[0])
            else:
                for a in args:
                    walk(a)

    walk(node)
    return seen


def _is_var(node: Any, name: str) -> bool:
    return isinstance(node, dict) and len(node) == 1 and "var" in node and _args(node["var"])[0] == name


def candidate_values(rule: Any, name: str) -> list:
    """Values worth trying for a missing var (SPEC.md "Candidate values")."""
    out: list = []

    def add(value: Any) -> None:
        if not any(_strict_eq(value, existing) for existing in out):
            out.append(value)

    def walk(n: Any) -> None:
        if isinstance(n, list):
            for item in n:
                walk(item)
            return
        if not isinstance(n, dict):
            return
        op, args = _split(n)
        if op in _COMPARISONS:
            left, right = args
            if _is_var(left, name) and not isinstance(right, dict):
                literal = right
            elif _is_var(right, name) and not isinstance(left, dict) and op != "in":
                literal = left
            else:
                literal = _MISSING
            if literal is not _MISSING:
                if op == "in" and isinstance(literal, list):
                    for item in literal:
                        add(item)
                elif _kind(literal) == "num" and op in ("<", "<=", ">", ">="):
                    for delta in (-1, 0, 1):
                        add(literal + delta)
                else:
                    add(literal)
        if op != "var":
            for a in args:
                walk(a)

    walk(rule)
    add(True)
    add(False)
    return out


@dataclass
class RuleResult:
    eligibility: str  # eligible, maybe, no
    ask_fact: str | None = None
    missing_facts: list[str] = field(default_factory=list)


def evaluate_rule(rule: dict, facts: dict, facts_needed: list[str] | tuple = ()) -> RuleResult:
    facts = facts or {}
    result = evaluate(rule, facts)
    if result is Tri.TRUE:
        return RuleResult("eligible")
    if result is Tri.FALSE:
        return RuleResult("no")
    order = [v for v in facts_needed if v] + [v for v in referenced_vars(rule) if v not in facts_needed]
    missing = [v for v in order if _lookup(facts, v) is _MISSING]
    outcomes = {name: {evaluate(rule, _set_path(facts, name, c)) for c in candidate_values(rule, name)} for name in missing}
    # 1) a fact that alone can make the rule TRUE; 2) a fact whose answer changes the result; 3) the first missing fact.
    ask = next((n for n in missing if Tri.TRUE in outcomes[n]), None) \
        or next((n for n in missing if len(outcomes[n]) > 1), None) \
        or (missing[0] if missing else None)
    return RuleResult("maybe", ask_fact=ask, missing_facts=missing)


# ---------------------------------------------------------------- human-readable reasons

_OP_TEXT = {"==": "is", "!=": "is not", "<": "is below", "<=": "is at most", ">": "is above", ">=": "is at least", "in": "is one of"}


def _fmt(value: Any) -> str:
    if isinstance(value, list):
        return ", ".join(_fmt(v) for v in value)
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)


def describe(node: Any) -> str:
    if not isinstance(node, dict):
        return _fmt(node)
    op, args = _split(node)
    if op == "var":
        return args[0]
    if op in ("and", "or"):
        joiner = " and " if op == "and" else " or "
        return "(" + joiner.join(describe(a) for a in args) + ")"
    if op == "!":
        return f"not {describe(args[0])}"
    left, right = args
    if isinstance(left, dict) and "var" in left and not isinstance(right, dict):
        return f"{_args(left['var'])[0]} {_OP_TEXT[op]} {_fmt(right)}"
    return f"{describe(left)} {_OP_TEXT[op]} {describe(right)}"


@dataclass
class ConditionResult:
    text: str
    result: Tri
    facts: list[str]


def explain(rule: dict, facts: dict) -> list[ConditionResult]:
    """One line per top-level condition, with its own three-valued result."""
    validate_rule(rule)
    op, args = _split(rule)
    children = args if op in ("and", "or") else [rule]
    return [ConditionResult(describe(c), _truthy(_eval(c, facts or {})), referenced_vars(c)) for c in children]

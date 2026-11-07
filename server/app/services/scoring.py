"""Career score and wildcards (plan v2 section 6). Pure functions, no I/O."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Protocol, Sequence

DEMAND = {"high": 1.0, "medium": 0.6, "low": 0.2}
WAGE_CAP_MONTH_INR = 40000
WEIGHTS = {"similarity": 0.40, "demand": 0.25, "reach": 0.20, "wage": 0.15}


class CareerLike(Protocol):
    id: str
    demand_tag: str
    train_cost_inr: int | None
    train_months: int | None
    needs_migration: bool
    wage_5y_month_inr: int | None
    embedding: list | None


def cosine(a: Sequence[float] | None, b: Sequence[float] | None) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return 0.0 if na == 0 or nb == 0 else max(0.0, dot / (na * nb))


def demand_score(career: CareerLike) -> float:
    return DEMAND.get((career.demand_tag or "").lower(), DEMAND["medium"])


def wage_score(career: CareerLike) -> float:
    return min((career.wage_5y_month_inr or 0) / WAGE_CAP_MONTH_INR, 1.0)


def reach_checks(career: CareerLike, constraints: dict[str, Any] | None) -> dict[str, bool]:
    """A missing constraint or missing career value counts as ok."""
    c = constraints or {}
    budget, max_months, can_migrate = c.get("budget_inr"), c.get("max_train_months"), c.get("can_migrate")
    return {
        "cost": budget is None or career.train_cost_inr is None or career.train_cost_inr <= budget,
        "time": max_months is None or career.train_months is None or career.train_months <= max_months,
        "place": (not career.needs_migration) or can_migrate is None or bool(can_migrate),
    }


def reach(career: CareerLike, constraints: dict[str, Any] | None) -> float:
    fails = sum(1 for ok in reach_checks(career, constraints).values() if not ok)
    return 1.0 if fails == 0 else 0.5 if fails == 1 else 0.1


@dataclass
class Scored:
    career: Any
    total: float
    similarity: float
    demand: float
    reach: float
    wage: float
    checks: dict[str, bool]


def score(career: CareerLike, profile_embedding: Sequence[float] | None, constraints: dict | None) -> Scored:
    sim = cosine(profile_embedding, career.embedding)
    dem, rch, wag = demand_score(career), reach(career, constraints), wage_score(career)
    total = WEIGHTS["similarity"] * sim + WEIGHTS["demand"] * dem + WEIGHTS["reach"] * rch + WEIGHTS["wage"] * wag
    return Scored(career, round(total, 4), round(sim, 4), dem, rch, round(wag, 4), reach_checks(career, constraints))


def wildcard_score(career: CareerLike) -> float:
    return 0.5 * demand_score(career) + 0.5 * wage_score(career)


def recommend(
    careers: Sequence[CareerLike],
    profile_embedding: Sequence[float] | None,
    constraints: dict | None,
    interest_ids: Sequence[str] = (),
    common_ids: Sequence[str] = (),
    n_fits: int = 3,
    n_wildcards: int = 2,
) -> tuple[list[Scored], list[Scored]]:
    scored = sorted((score(c, profile_embedding, constraints) for c in careers), key=lambda s: (-s.total, s.career.id))
    fits = scored[:n_fits]
    excluded = {s.career.id for s in fits} | set(interest_ids) | set(common_ids)
    pool = [s for s in scored if s.career.id not in excluded]
    wildcards = sorted(pool, key=lambda s: (-wildcard_score(s.career), s.career.id))[:n_wildcards]
    return fits, wildcards


def reasons(s: Scored) -> list[str]:
    out = []
    if s.similarity >= 0.3:
        out.append("Matches the skills in your stories")
    if s.demand >= 1.0:
        out.append("High demand near you")
    if all(s.checks.values()):
        out.append("Training fits your budget, time and location")
    else:
        if not s.checks["cost"]:
            out.append("Training costs more than your budget")
        if not s.checks["time"]:
            out.append("Training takes longer than you wanted")
        if not s.checks["place"]:
            out.append("Needs moving to another city")
    if s.wage >= 0.75:
        out.append("Good income after 5 years")
    return out or ["A possible path worth exploring"]


def odds_label(career: CareerLike) -> str:
    return {"high": "good", "medium": "fair", "low": "tough"}.get((career.demand_tag or "").lower(), "fair")

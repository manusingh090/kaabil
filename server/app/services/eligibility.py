"""Haq engine: rules decide eligibility; reasons are generated from the rule itself, not by an LLM."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Scheme
from app.schemas.core import ReasonOut, SchemeResult
from app.services import rules

_ORDER = {"eligible": 0, "maybe": 1, "no": 2}


def check_scheme(scheme: Scheme, facts: dict) -> SchemeResult:
    result = rules.evaluate_rule(scheme.rule, facts, scheme.facts_needed or [])
    reasons = [ReasonOut(text=c.text, result=c.result.value) for c in rules.explain(scheme.rule, facts)]
    return SchemeResult(
        scheme_id=scheme.id, name=scheme.name, benefit_inr=scheme.benefit_inr, result=result.eligibility,
        ask_fact=result.ask_fact, missing_facts=result.missing_facts, reasons=reasons, documents=scheme.documents or [],
        deadline=scheme.deadline, apply_url=scheme.apply_url, source_url=scheme.source_url, last_checked=scheme.last_checked,
    )


def check_all(db: Session, facts: dict, scheme_ids: list[str] | None = None) -> list[SchemeResult]:
    query = select(Scheme).order_by(Scheme.id)
    if scheme_ids:
        query = query.where(Scheme.id.in_(scheme_ids))
    results = [check_scheme(s, facts) for s in db.scalars(query)]
    return sorted(results, key=lambda r: (_ORDER[r.result], -r.benefit_inr, r.scheme_id))

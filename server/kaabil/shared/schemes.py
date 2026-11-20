"""The scheme catalogue (Find money): every amount, date, link and clause comes from here, never an LLM.

Seeded into MongoDB's `schemes` collection by `scripts/seed_schemes.py` from `scripts/data/schemes.json`.
Each scheme keeps its official clauses word for word; each criterion points at one clause and, when it
is a hard limit, carries a rule the code checks (income, course, study mode, college type...). The AI
judges every criterion from the clause text; a rule's "not met" vetoes it (docs/KAABIL.md, section 4).
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from pydantic import Field, model_validator

from kaabil.shared.common import Amount, Clause, Model, OfficialUrl, Slug
from kaabil.shared.domain import Deadline, FactKey, FactValue

RuleOp = Literal["<=", ">=", "<", ">", "==", "!=", "in", "not_in"]


class HardRule(Model):
    """A hard limit on one confirmed fact, e.g. family_income_inr_year <= 450000."""

    key: FactKey
    op: RuleOp
    value: FactValue | list[FactValue]

    @model_validator(mode="after")
    def _list_only_for_in(self) -> HardRule:
        if (self.op in ("in", "not_in")) != isinstance(self.value, list):
            raise ValueError("`in` and `not_in` take a list; other operators take one value")
        return self


class SchemeCriterion(Model):
    id: Slug = Field(examples=["regular_course"])
    text: str = Field(min_length=1, max_length=300, description="Plain English, shown to the student")
    clause_id: str = Field(max_length=32, description="The clause this criterion comes from")
    rule: HardRule | None = Field(None, description="None when only the AI can judge it")


class SchemeDocument(Model):
    id: Slug = Field(examples=["income_certificate"])
    name: str = Field(min_length=1, max_length=120)
    note: str | None = Field(None, max_length=200)


Title = Annotated[str, Field(min_length=1, max_length=200)]


class SchemeEntry(Model):
    id: Slug
    name: Title = Field(description="The official name, never translated (glossary lock)")
    short_name: str = Field(max_length=60, description="Used in speech; also never translated")
    level: Literal["central", "state"]
    state: str | None = Field(None, max_length=60, description="For state schemes")
    summary: str = Field(
        min_length=1, max_length=400, description="Plain English: who it is for, what it pays"
    )
    benefit: str = Field(min_length=1, max_length=300, description="What it pays, in plain English")
    amounts: list[Amount] = Field(
        default_factory=list, description="Fixed sums only; a scheme paying a share of fees has none"
    )
    clauses: list[Clause] = Field(min_length=1, description="Official text, word for word")
    criteria: list[SchemeCriterion] = Field(min_length=1)
    documents: list[SchemeDocument] = Field(default_factory=list)
    deadline: Deadline
    apply_url: OfficialUrl
    checked: str = Field(max_length=400, description="How and when the clauses were checked")

    @model_validator(mode="after")
    def _criteria_cite_real_clauses(self) -> SchemeEntry:
        ids = {c.clause_id for c in self.clauses}
        for clause in self.clauses:
            if clause.scheme_id != self.id:
                raise ValueError(f"clause {clause.clause_id} belongs to {clause.scheme_id}, not {self.id}")
        for criterion in self.criteria:
            if criterion.clause_id not in ids:
                raise ValueError(f"criterion {criterion.id} cites unknown clause {criterion.clause_id}")
        return self

    def clause(self, clause_id: str) -> Clause | None:
        return next((c for c in self.clauses if c.clause_id == clause_id), None)

    def facts_needed(self) -> list[FactKey]:
        return list(dict.fromkeys(c.rule.key for c in self.criteria if c.rule is not None))

    def deadline_passed(self, today: date) -> bool:
        return self.deadline.closes_on is not None and self.deadline.closes_on < today


class SchemeCatalogue(Model):
    version: int = Field(ge=1)
    updated: str = Field(max_length=20)
    schemes: list[SchemeEntry] = Field(min_length=1)

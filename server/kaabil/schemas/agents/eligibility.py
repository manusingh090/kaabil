"""Eligibility Agent (Find money). The AI judges each criterion from the official text; the rules
engine then checks hard limits and can veto. The final verdicts are made in code."""

from __future__ import annotations

from pydantic import Field

from kaabil.schemas.common import Model, Slug, Verdict
from kaabil.schemas.domain import FactKey


class CriterionJudgementOut(Model):
    criterion_id: str = Field(max_length=40)
    criterion: str = Field(max_length=300)
    verdict: Verdict
    clause_id: str = Field(max_length=32, description="Must be a clause the agent was given")
    quote: str = Field(max_length=400, description="Words from that clause that support the verdict")
    reason: str = Field(max_length=300)
    facts_used: list[FactKey] = Field(default_factory=list)


class SchemeJudgementOut(Model):
    scheme_id: Slug
    criteria: list[CriterionJudgementOut] = Field(min_length=1)
    missing_document_ids: list[Slug] = Field(
        default_factory=list, description="Ids from the scheme's document list only"
    )


class FactReadOut(Model):
    """Numbers and facts heard in the student's message, for the read-back before any rule check.

    'teen lakh' must become 300000 here; the student confirms it before it is used.
    """

    key: FactKey
    value: str | int | float | bool
    said_as: str = Field(max_length=200)

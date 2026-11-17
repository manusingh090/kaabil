"""Find money: schemes and the eligibility check."""

from __future__ import annotations

from pydantic import Field

from kaabil.schemas.common import Amount, Model, OfficialUrl, Slug
from kaabil.schemas.domain import Deadline, DocumentNeeded, Fact, SchemeResult


class SchemeOut(Model):
    scheme_id: Slug
    name: str = Field(description="Official name, never translated")
    name_local: str | None = None
    summary: str
    provider: str
    amounts: list[Amount]
    deadline: Deadline
    documents: list[DocumentNeeded]
    apply_url: OfficialUrl


class EligibilityCheckIn(Model):
    scheme_ids: list[Slug] | None = Field(None, description="None = every active scheme for the student")


class EligibilityCheckOut(Model):
    results: list[SchemeResult] = Field(description="Eligible first, then not sure, then not eligible")
    facts_used: list[Fact] = Field(description="Only confirmed facts are used by the rules")
    missing_facts: list[str] = Field(
        default_factory=list, description="Facts that would turn 'not sure' into an answer"
    )

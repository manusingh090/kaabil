"""Eligibility Agent (Find money): what each LLM call must return. Code validates and decides.

The AI judges each criterion from the official clause text and must quote that clause; the rules
engine (eligibility_rules.py) then checks hard limits and can veto. Amounts, dates and links never
come from here. Lengths and value types are loose on purpose: code checks ranges and drops bad values.
"""

from __future__ import annotations

from pydantic import Field

from kaabil.shared.common import Model, Verdict


class MoneyFactsOut(Model):
    """The answer to Find money's question. Only what the student said; null for anything else."""

    study_mode: str | None = Field(None, description="regular, distance or open")
    institution_type: str | None = Field(None, description="government, aided, local_body or private")
    class12_percentile: float | None = Field(
        None, description="Only if the student says 'percentile'; a percentage is not a percentile"
    )
    last_exam_percent: float | None = Field(None, description="Marks in their last exam, in percent")
    holds_other_scholarship: bool | None = Field(None, description="Already gets a scholarship or stipend")
    family_income_inr_year: int | None = Field(
        None, description="Whole rupees a year: 'three lakh' is 300000, '2.5 lakh' is 250000"
    )
    gender: str | None = Field(None, description="female, male or other, only if the student said it")
    quote: str | None = Field(None, max_length=1000, description="Exact words from student_message")


class CriterionJudgementOut(Model):
    criterion_id: str = Field(max_length=40, description="One of the scheme's criterion ids")
    verdict: Verdict
    clause_id: str = Field(max_length=32, description="The clause the criterion cites")
    quote: str = Field(max_length=600, description="Exact words from that clause that support the verdict")
    reason: str = Field(max_length=400, description="Plain English for the student, as 'you'")


class SchemeJudgementOut(Model):
    criteria: list[CriterionJudgementOut] = Field(default_factory=list)

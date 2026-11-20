"""Find money: the student's latest check and the scheme catalogue.

The check is made in the chat (`POST /chat/turn` with `button=eligibility`); these endpoints read it
back and show a scheme in full. Every amount, date, clause and link is from the catalogue.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import Field

from kaabil.shared.common import Amount, Lang, Model, OfficialUrl, Slug
from kaabil.shared.domain import Deadline, SchemeResult


class EligibilityOut(Model):
    lang: Lang
    summary: str = Field(description="English; the chat reply carried the translated, spoken version")
    results: list[SchemeResult] = Field(description="Eligible first, then not sure, then not eligible")
    updated_at: datetime


class SchemeSummaryOut(Model):
    """One scheme in the list: enough to decide whether to open it."""

    id: Slug
    name: str = Field(description="The official name, never translated")
    short_name: str
    level: str
    state: str | None
    summary: str
    benefit: str
    amounts: list[Amount]
    deadline: Deadline
    apply_url: OfficialUrl

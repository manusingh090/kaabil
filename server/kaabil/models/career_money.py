"""Cost, payback and salary data for career routes (Plan my path), kept apart from the catalogue."""

from __future__ import annotations

from datetime import datetime
from typing import ClassVar, Literal

from pydantic import Field

from kaabil.models.base import Document
from kaabil.shared.career_money import Assumptions, CareerMoney, SchemeTerms
from kaabil.shared.common import Slug, utcnow


class CareerMoneyDoc(Document):
    """One path's money data. `_id` is the career slug. Written only by `scripts/seed_career_money.py`."""

    collection: ClassVar[str] = "career_money"

    id: Slug = Field(alias="_id")
    entry: CareerMoney
    version: int = Field(ge=1)
    updated_at: datetime = Field(default_factory=utcnow)


class CareerMoneyAssumptions(Document):
    """The one shared table: fares, hostel, study days, and the years each scheme pays."""

    collection: ClassVar[str] = "career_money_assumptions"

    id: Literal["current"] = Field("current", alias="_id")
    assumptions: Assumptions
    schemes: dict[Slug, SchemeTerms] = Field(default_factory=dict)
    version: int = Field(ge=1)
    updated_at: datetime = Field(default_factory=utcnow)

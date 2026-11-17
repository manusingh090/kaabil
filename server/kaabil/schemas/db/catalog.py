"""The checked catalogue: skills, careers and institutes. Careers only ever come from here."""

from __future__ import annotations

from typing import ClassVar, Literal

from pydantic import Field

from kaabil.schemas.common import GeoPoint, Lang, Model, MonthsRange, Place, RupeeRange, Slug, Source
from kaabil.schemas.db.base import CatalogDoc, Embedding, Index

CourseLevel = Literal["school", "iti", "diploma", "ug", "pg", "certificate", "on_the_job"]
DemandLevel = Literal["low", "medium", "high"]
Regulator = Literal["ugc", "aicte", "ncvt", "scvt", "state_board"]


class Skill(CatalogDoc):
    collection: ClassVar[str] = "skills"

    name: str = Field(max_length=80, examples=["Phone repair"])
    names_local: dict[Lang, str] = Field(default_factory=dict)
    synonyms: list[str] = Field(default_factory=list, description="Words students use for it, any language")


class EntryRoute(Model):
    """One way into a career: what to study, how long, what it costs."""

    title: str = Field(max_length=120, examples=["B.Com, then a Tally certificate"])
    min_qualification: CourseLevel
    duration_months: MonthsRange
    cost: RupeeRange
    course_ids: list[Slug] = Field(default_factory=list)


class Demand(Model):
    level: DemandLevel
    source: Source


class Career(CatalogDoc):
    collection: ClassVar[str] = "careers"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="sector", keys=(("sector", 1),)),
        Index(name="skills", keys=(("skill_ids", 1),)),
    )

    title: str = Field(max_length=120, examples=["Accounts assistant"])
    titles_local: dict[Lang, str] = Field(default_factory=dict)
    summary: str = Field(max_length=600, description="Simple English; also the text that is embedded")
    sector: str = Field(max_length=60, examples=["finance"])
    skill_ids: list[Slug] = Field(default_factory=list)
    interest_tags: list[str] = Field(default_factory=list)
    entry_routes: list[EntryRoute] = Field(min_length=1)
    income_start: RupeeRange = Field(description="Monthly range when starting")
    income_later: RupeeRange | None = Field(None, description="Monthly range after about 5 years")
    demand: Demand
    can_work_from_village: bool = Field(description="Feeds the 'near-home option' guardrail")
    big_choice: bool = Field(
        False, description="Needs moving city or high fees: show 'talk to a teacher or parent first'"
    )
    embedding: Embedding | None = None


class Institute(CatalogDoc):
    """Only institutes on official lists (UGC, AICTE, NCVT...) are stored."""

    collection: ClassVar[str] = "institutes"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="location", keys=(("location", "2dsphere"),)),
        Index(name="district_level", keys=(("place.district", 1), ("course_levels", 1))),
    )

    name: str = Field(max_length=160)
    regulator: Regulator
    approval_id: str = Field(max_length=60, description="The id on the regulator's official list")
    kind: Literal["government", "aided", "private"]
    course_levels: list[CourseLevel] = Field(min_length=1)
    course_ids: list[Slug] = Field(default_factory=list)
    place: Place
    location: GeoPoint | None = None
    annual_fees: RupeeRange | None = None
    source: Source

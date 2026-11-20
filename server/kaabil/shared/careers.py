"""The career catalogue (Plan my path): every fact a career card shows comes from here, never from an LLM.

Seeded into MongoDB's `careers` collection by `scripts/seed_careers.py` from `scripts/data/careers.json`
(59 paths, 13 STEM and 46 non-STEM). Money is whole rupees; `pay.basis` says whether a figure is from
an official notification or an estimate, and each path's `sources` says what was checked.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import ConfigDict, Field, HttpUrl

from kaabil.shared.common import Lang, Model, Rupees, Slug

EntryLevel = Literal[
    "any",
    "class_8",
    "class_10",
    "class_12",
    "class_12_science",
    "class_12_pcb",
    "class_12_pcm_or_pcb",
    "class_12_commerce",
    "graduate",
]
"""The minimum completed qualification a route needs."""

Where = Literal["local", "district", "city", "online", "distance"]
"""Where the student studies or trains for this route."""

WorkType = Literal["government", "private", "self-employment"]
Line = Annotated[str, Field(min_length=1, max_length=300)]


class LocalText(Model):
    en: str = Field(min_length=1, max_length=120)
    hi: str | None = Field(None, max_length=120)
    mr: str | None = Field(None, max_length=120)

    def get(self, lang: Lang) -> str:
        value: str | None = getattr(self, lang)
        return value or self.en


class CostRange(Model):
    min: Rupees
    max: Rupees
    note: str | None = Field(None, max_length=300)


class CareerRoute(Model):
    id: Slug
    from_: EntryLevel = Field(alias="from")
    label: Line
    where: Where
    duration: str = Field(max_length=120)
    cost: CostRange
    min_age: float | None = Field(None, ge=10, le=40)
    max_age: float | None = Field(None, ge=10, le=60)
    min_marks: float | None = Field(None, ge=0, le=100)
    needs_maths: bool | None = None
    steps: list[Line] = Field(min_length=1, max_length=10)

    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class Pay(Model):
    start: str = Field(max_length=200)
    basis: Literal["official", "estimate"]
    note: str | None = Field(None, max_length=300)


class Link(Model):
    name: str = Field(max_length=120)
    url: HttpUrl


class Source(Link):
    checked: str = Field(max_length=300, description="How this fact was checked")


class OfficialLearn(Model):
    """Syllabus extracted from a government curriculum PDF and approved by a person."""

    modules: list[Line] = Field(default_factory=list, max_length=40)
    roles: list[Line] = Field(default_factory=list, max_length=20)
    source_url: HttpUrl
    approved_by: str = Field(max_length=80)


class CareerEntry(Model):
    id: Slug
    title: LocalText
    sector: str = Field(max_length=60)
    stem: bool
    work_type: list[WorkType] = Field(min_length=1)
    summary: Line
    tags: list[str] = Field(default_factory=list, max_length=40)
    routes: list[CareerRoute] = Field(min_length=1)
    learn: list[Line] = Field(min_length=1, max_length=20)
    ladder: list[Line] = Field(min_length=1, max_length=12)
    pay: Pay
    earn_after: str = Field(max_length=120)
    skills_now: list[Line] = Field(default_factory=list, max_length=10)
    free_learning: list[Link] = Field(default_factory=list, max_length=10)
    sources: list[Source] = Field(default_factory=list, max_length=10)
    state_links: dict[str, Link] = Field(default_factory=dict)
    ingest: list[HttpUrl] = Field(default_factory=list, description="Official curriculum PDFs (Data Updater)")
    official: OfficialLearn | None = None

    def route(self, route_id: str) -> CareerRoute | None:
        return next((r for r in self.routes if r.id == route_id), None)


class Catalogue(Model):
    version: int = Field(ge=1)
    updated: str = Field(max_length=20)
    careers: list[CareerEntry] = Field(min_length=1)

"""The map (PLAN_NEXT 4.3): institutes with a location, and district centres for students who have not
shared their location. Seeded by scripts/seed_places.py."""

from __future__ import annotations

from datetime import date, datetime
from typing import ClassVar, Literal

from pydantic import Field

from kaabil.models.base import Document, Index
from kaabil.shared.common import Slug, utcnow
from kaabil.shared.geo import GeoPoint

InstituteKind = Literal["iti", "polytechnic", "college"]


class Institute(Document):
    """An ITI, polytechnic or college. `career_ids` link it to Plan my path's catalogue, so the map can
    show "institutes that fit" the student's paths."""

    collection: ClassVar[str] = "places"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="point", keys=(("point", "2dsphere"),)),
        Index(name="district", keys=(("district", 1),)),
        Index(name="careers", keys=(("career_ids", 1),)),
    )

    id: Slug = Field(alias="_id")
    kind: InstituteKind
    name: str = Field(max_length=160)
    district: str = Field(max_length=60)
    taluka: str | None = Field(None, max_length=60)
    state: str = Field(max_length=60)
    point: GeoPoint
    approximate: bool = Field(True, description="Location from public maps, not surveyed")
    courses: list[str] = Field(default_factory=list, max_length=30)
    career_ids: list[Slug] = Field(default_factory=list)
    listing: str = Field("", max_length=120, description="Official listing to confirm it on")
    source: str = Field("", max_length=400)
    checked_at: date | None = None
    updated_at: datetime = Field(default_factory=utcnow)


class District(Document):
    """A district's headquarters as a map centre. `_id` is 'state_district' in snake case."""

    collection: ClassVar[str] = "districts"
    indexes: ClassVar[tuple[Index, ...]] = (Index(name="names", keys=(("names", 1),)),)

    id: str = Field(alias="_id", max_length=80)
    name: str = Field(max_length=60)
    state: str = Field(max_length=60)
    point: GeoPoint
    names: list[str] = Field(default_factory=list, description="Lower-case name and aliases, for lookup")
    source: str = Field("", max_length=300)


class MissionSite(Document):
    """Where a Village Mission can be done: a village, a GPS point and a radius in metres.

    The map shows these as Gaon Missions. They are also what a Proof Checker needs to judge location:
    a proof photo for this mission should carry GPS within `radius_m` of `point`, or anywhere in the village
    while `approximate` (checked by MissionService; see server/README.md, Near me)."""

    collection: ClassVar[str] = "mission_sites"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="point", keys=(("point", "2dsphere"),)),
        Index(name="mission", keys=(("mission_id", 1),)),
    )

    id: Slug = Field(alias="_id")
    mission_id: Slug
    village: str = Field(max_length=80)
    taluka: str | None = Field(None, max_length=60)
    district: str = Field(max_length=60)
    state: str = Field(max_length=60)
    point: GeoPoint
    radius_m: int = Field(25, ge=10, le=500, description="A proof photo should be taken within this distance")
    approximate: bool = Field(
        True, description="Village centre from public maps until a person sets the spot"
    )
    active: bool = True
    checked_at: date | None = None

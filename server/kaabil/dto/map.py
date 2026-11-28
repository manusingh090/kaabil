"""Near me (PLAN_NEXT 4.3 and 4.9): one light request for the map, details on tap."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import Field

from kaabil.shared.common import Model, Slug

ItemKind = Literal["institute", "mentor", "opening", "mission"]
CentreSource = Literal["location", "district", "default"]


class MapCentre(Model):
    lat: float
    lon: float
    source: CentreSource = Field(
        description="location: the phone or laptop's position; district: the student's district centre; "
        "default: no location and no district known"
    )
    district: str | None = None
    label: str = Field(description="What to show, e.g. 'Near you' or 'Satara district'")


class MapItem(Model):
    """One pin: just what the pin and the list row need."""

    id: str
    kind: ItemKind
    sub_kind: str = Field(
        description="iti / polytechnic / college; job / internship / task; mentor; a mission id"
    )
    lat: float
    lon: float
    title: str
    subtitle: str = ""
    distance_km: float
    fits: bool = Field(description="Leads to (or helps with) a path in the student's plan")
    approximate: bool = Field(False, description="Placed at an approximate spot (e.g. the district centre)")
    radius_m: int | None = Field(
        None, description="Gaon Missions: the proof photo should be taken this close"
    )


class JobCounts(Model):
    """Counts near the student by kind (PLAN_NEXT 4.9). Only from Kaabil's own data for now; government
    and apprenticeship portal counts wait until their terms of use are checked (PLAN_NEXT section 9)."""

    institutes: int = 0
    institutes_fit: int = 0
    mentors: int = 0
    jobs: int = 0
    internships: int = 0
    tasks: int = 0
    missions: int = Field(0, description="Gaon (Village) Mission sites within the radius")
    note: str = "Counts from Kaabil's own data; government and apprenticeship listings are being added."


class MapOut(Model):
    centre: MapCentre
    radius_km: float
    items: list[MapItem] = Field(
        description="Nearest first, fitting ones first within each kind; at most 150"
    )
    counts: JobCounts
    careers: list[str] = Field(
        default_factory=list, description="Titles of the paths 'fits' was checked against"
    )


class CareerNearby(Model):
    """What is near the student for one plan path, worked out by code (no model): shown on the card with
    a "See on map" link."""

    career_id: Slug
    institutes: int = Field(description="Institutes within the radius that lead to this path")
    nearest_institute: str | None = None
    nearest_institute_id: str | None = None
    nearest_km: float | None = None
    mentors: int = 0
    openings: int = 0


class PlaceCareer(Model):
    career_id: Slug
    title: str
    in_my_plan: bool
    has_cost: bool
    net_low: int | None = Field(None, description="Rupees, after scholarships the student may get")
    net_high: int | None = None
    payback_month: int | None = Field(None, description="At typical starting pay")


class PlaceOut(Model):
    id: Slug
    kind: str
    name: str
    district: str
    taluka: str | None
    state: str
    lat: float
    lon: float
    approximate: bool
    courses: list[str]
    careers: list[PlaceCareer]
    listing: str
    source: str
    checked_at: date | None
    directions_url: str = Field(description="Opens directions in a maps app")

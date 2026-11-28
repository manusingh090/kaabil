from typing import Annotated

from fastapi import APIRouter, Path, Query
from fastapi.responses import JSONResponse

from kaabil.controllers.deps import Maps, SignedIn, Texts, in_reader_lang
from kaabil.core.http import ERRORS, roles
from kaabil.dto.map import JobCounts, MapOut, PlaceOut
from kaabil.shared.common import Lang
from kaabil.shared.geo import GeoPoint

router = APIRouter(tags=["near me (map)"], responses=ERRORS)

PEOPLE = roles("student", "mentor", "teacher")
Lat = Annotated[
    float | None, Query(ge=-90, le=90, description="The device's position, if the student allowed it")
]
Lon = Annotated[float | None, Query(ge=-180, le=180)]
Radius = Annotated[float, Query(ge=1, le=150, description="Search radius in km")]


def _near(lat: float | None, lon: float | None) -> GeoPoint | None:
    return GeoPoint.at(lat, lon) if lat is not None and lon is not None else None


@router.get("/map", response_model=MapOut, openapi_extra=PEOPLE)
async def near_me(
    me: SignedIn,
    maps: Maps,
    texts: Texts,
    lat: Lat = None,
    lon: Lon = None,
    radius_km: Radius = 40,
    career: Annotated[str | None, Query(max_length=64)] = None,
    lang: Annotated[Lang, Query()] = "en",
) -> JSONResponse:
    """Everything for the Near me map in one light request: institutes (those that fit the student's
    plan first), mentors and openings near the centre, and counts. The centre is `lat`/`lon` when given,
    else the student's district centre. At most 150 pins; details on tap."""
    out = await maps.near_me(me, _near(lat, lon), radius_km, career, lang)
    return await in_reader_lang(texts, out, me.id, lang, keep=frozenset({"label", "district"}))


@router.get("/places/{place_id}", response_model=PlaceOut, openapi_extra=PEOPLE)
async def place(
    place_id: Annotated[str, Path(pattern=r"^[a-z0-9]+(?:_[a-z0-9]+)*$", max_length=64)],
    me: SignedIn,
    maps: Maps,
    lang: Annotated[Lang, Query()] = "en",
) -> PlaceOut:
    """An institute: courses, the paths it leads to (with net cost and payback for the student where the
    cost data exists), where its details come from, and a directions link."""
    return await maps.place(me, place_id, lang)


@router.get("/jobs/counts", response_model=JobCounts, openapi_extra=PEOPLE)
async def job_counts(
    me: SignedIn, maps: Maps, lat: Lat = None, lon: Lon = None, radius_km: Radius = 40
) -> JobCounts:
    """Jobs, internships, tasks, mentors and institutes near the student (PLAN_NEXT 4.9)."""
    return await maps.counts(me, _near(lat, lon), radius_km)

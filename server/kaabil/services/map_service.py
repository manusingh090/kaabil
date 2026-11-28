"""Near me (PLAN_NEXT 4.3 and 4.9): institutes that fit the student's paths, mentors and openings near
them, and job counts, in one light request. Built for speed: index-backed `$geoNear`, only pin fields,
no model calls; details are read on tap (`GET /places/{id}`).

The centre is the position the app sends (phone or laptop location, after the student allows it), else
the student's district centre from the gazetteer, else a default; the app shows the district at once and
moves to the exact spot when the location arrives."""

from __future__ import annotations

import asyncio

from kaabil.core.http import ApiError
from kaabil.dto.map import CareerNearby, JobCounts, MapCentre, MapItem, MapOut, PlaceCareer, PlaceOut
from kaabil.repositories.career_repository import CareerRepository
from kaabil.repositories.employer_job_repository import EmployerJobRepository
from kaabil.repositories.mentor_repository import MentorRepository
from kaabil.repositories.mongo import Db
from kaabil.repositories.place_repository import PlaceRepository
from kaabil.repositories.profile_repository import ProfileRepository
from kaabil.repositories.user_repository import UserRepository
from kaabil.services.auth_service import Principal
from kaabil.services.career_cost_service import CareerCostService, make_career_cost_service
from kaabil.shared.common import Lang
from kaabil.shared.domain import Studies
from kaabil.shared.geo import GeoPoint, km_between

DEFAULT_CENTRE = GeoPoint.at(18.5204, 73.8567)  # Pune: the pilot's centre when nothing else is known
MAX_ITEMS = 150
INSTITUTE_LIMIT = 100
MENTOR_LIMIT = 30
PER_PERIOD: dict[str, dict[Lang, str]] = {
    "hour": {"en": "an hour", "hi": "प्रति घंटा", "mr": "प्रति तास"},
    "day": {"en": "a day", "hi": "प्रति दिन", "mr": "प्रति दिवस"},
    "week": {"en": "a week", "hi": "प्रति सप्ताह", "mr": "प्रति आठवडा"},
    "month": {"en": "a month", "hi": "प्रति माह", "mr": "दरमहा"},
    "task": {"en": "for the work", "hi": "पूरे काम के", "mr": "पूर्ण कामासाठी"},
}
KIND_WORDS = {"iti": "ITI", "polytechnic": "Polytechnic", "college": "College"}


def directions_url(point: GeoPoint) -> str:
    return f"https://www.google.com/maps/dir/?api=1&destination={point.lat:.5f},{point.lon:.5f}"


class MapService:
    def __init__(
        self,
        places: PlaceRepository,
        mentors: MentorRepository,
        profiles: ProfileRepository,
        careers: CareerRepository,
        users: UserRepository,
        jobs: EmployerJobRepository | None = None,
        costs: CareerCostService | None = None,
    ) -> None:
        self._places = places
        self._mentors = mentors
        self._profiles = profiles
        self._careers = careers
        self._users = users
        self._costs = costs
        self._jobs = jobs

    async def _home_district(self, me: Principal) -> str | None:
        if me.role == "student":
            profile = await self._profiles.get(me.id)
            if profile is not None:
                district = Studies.from_facts(profile.facts).district
                if district:
                    return district
        user = await self._users.get(me.id)
        if user is not None and user.place.district:
            return user.place.district
        if me.role == "mentor":
            mentor = await self._mentors.mentor(me.id)
            return mentor.district if mentor else None
        return None

    async def centre(self, me: Principal, near: GeoPoint | None) -> tuple[MapCentre, GeoPoint]:
        district_name = await self._home_district(me)
        district = await self._places.district(district_name) if district_name else None
        if near is not None:
            label = "Near you"
            return MapCentre(
                lat=near.lat, lon=near.lon, source="location", district=district_name, label=label
            ), near
        if district is not None:
            centre = MapCentre(
                lat=district.point.lat,
                lon=district.point.lon,
                source="district",
                district=district.name,
                label=f"{district.name} district",
            )
            return centre, district.point
        label = "Pune (set your district in your profile)"
        p = DEFAULT_CENTRE
        return MapCentre(lat=p.lat, lon=p.lon, source="default", district=None, label=label), p

    async def _wanted(self, me: Principal, career: str | None) -> list[str]:
        if career:
            return [career]
        if me.role == "student":
            plan = await self._careers.plan(me.id)
            return [c.career_id for c in plan.cards] if plan else []
        if me.role == "mentor":
            mentor = await self._mentors.mentor(me.id)
            return mentor.career_ids if mentor else []
        return []

    async def _mission_items(self, point: GeoPoint, radius_km: float, lang: Lang) -> list[MapItem]:
        """Gaon ke kaam near the centre: published employer vacancies that have a place on the map. Open
        to every student, so they always count as fitting. Titles are the employer's own words."""
        if self._jobs is None:
            return []
        items = []
        for job, km in await self._jobs.published_near(point, radius_km):
            d = job.details
            if job.point is None or not d.role:
                continue
            pay = f"₹{d.pay:,} {PER_PERIOD[d.period][lang]}" if d.pay and d.period else None
            items.append(
                MapItem(
                    id=job.id,
                    kind="mission",
                    sub_kind="job",
                    lat=job.point.lat,
                    lon=job.point.lon,
                    title=d.role,
                    subtitle=" · ".join(x for x in (d.village, d.shop, pay) if x),
                    distance_km=round(km, 1),
                    fits=True,
                    approximate=False,
                    radius_m=job.radius_m,
                )
            )
        return items

    async def near_me(
        self,
        me: Principal,
        near: GeoPoint | None = None,
        radius_km: float = 40,
        career: str | None = None,
        lang: Lang = "en",
    ) -> MapOut:
        centre, point = await self.centre(me, near)
        wanted = set(await self._wanted(me, career))
        titles = await self._careers.titles(sorted(wanted), lang)
        items: list[MapItem] = []
        counts = JobCounts()

        institutes = []
        for raw, km in await self._places.institutes_near(point, radius_km, INSTITUTE_LIMIT):
            fits = bool(wanted & set(raw.get("career_ids", [])))
            lon, lat = raw["point"]["coordinates"]
            courses = raw.get("courses", [])[:2]
            institutes.append(
                MapItem(
                    id=raw["_id"],
                    kind="institute",
                    sub_kind=raw["kind"],
                    lat=lat,
                    lon=lon,
                    title=raw["name"],
                    subtitle=" · ".join([KIND_WORDS.get(raw["kind"], raw["kind"]), *courses]),
                    distance_km=round(km, 1),
                    fits=fits,
                    approximate=bool(raw.get("approximate", True)),
                )
            )
        institutes.sort(key=lambda i: (not i.fits, i.distance_km))
        counts.institutes = len(institutes)
        counts.institutes_fit = sum(1 for i in institutes if i.fits)

        mentors = []
        for mentor, km in await self._mentors.mentors_near(point, radius_km, MENTOR_LIMIT):
            if mentor.point is None:
                continue
            user = await self._users.get(mentor.id)
            mentors.append(
                MapItem(
                    id=mentor.id,
                    kind="mentor",
                    sub_kind="mentor",
                    lat=mentor.point.lat,
                    lon=mentor.point.lon,
                    title=user.name if user and user.name else "Mentor",
                    subtitle=mentor.title,
                    distance_km=round(km, 1),
                    fits=bool(wanted & set(mentor.career_ids)),
                    approximate=True,  # the centre of the area the mentor covers, never a home
                )
            )
        mentors.sort(key=lambda m: (not m.fits, m.distance_km))
        counts.mentors = len(mentors)

        openings = []
        district_points: dict[str, GeoPoint | None] = {}
        for opening in await self._mentors.openings():
            if not opening.district:
                continue
            if opening.district not in district_points:
                d = await self._places.district(opening.district)
                district_points[opening.district] = d.point if d else None
            at = district_points[opening.district]
            if at is None:
                continue
            km = km_between(point, at)
            if km > radius_km:
                continue
            org = await self._mentors.organisation(opening.organisation_id)
            openings.append(
                MapItem(
                    id=opening.id,
                    kind="opening",
                    sub_kind=opening.kind,
                    lat=at.lat,
                    lon=at.lon,
                    title=opening.title,
                    subtitle=org.name if org else "",
                    distance_km=round(km, 1),
                    fits=bool(wanted & set(opening.career_ids)),
                    approximate=True,  # placed at the district centre
                )
            )
            if opening.kind == "job":
                counts.jobs += 1
            elif opening.kind == "internship":
                counts.internships += 1
            else:
                counts.tasks += 1
        openings.sort(key=lambda o: (not o.fits, o.distance_km))

        missions = await self._mission_items(point, radius_km, lang)
        counts.missions = len(missions)
        items = institutes + mentors + openings + missions
        return MapOut(
            centre=centre,
            radius_km=radius_km,
            items=items[:MAX_ITEMS],
            counts=counts,
            careers=[titles.get(c, c) for c in sorted(wanted)],
        )

    async def place(self, me: Principal, place_id: str, lang: Lang = "en") -> PlaceOut:
        institute = await self._places.institute(place_id)
        if institute is None:
            raise ApiError(404, "place_not_found", "No place with this id")
        wanted = set(await self._wanted(me, None))
        titles = await self._careers.titles(institute.career_ids, lang)

        async def row_for(career_id: str) -> PlaceCareer:
            row = PlaceCareer(
                career_id=career_id,
                title=titles.get(career_id, career_id),
                in_my_plan=career_id in wanted,
                has_cost=False,
            )
            if self._costs is None:
                return row
            try:
                cost = await self._costs.cost(me.id, career_id, lang=lang)
            except ApiError:
                return row
            if cost.available and cost.routes:
                first = cost.routes[0]
                pay = first.payback_typical_pay
                row.has_cost = True
                row.net_low, row.net_high = first.net_low, first.net_high
                row.payback_month = pay.month if pay else None
            return row

        # One cost per path, worked out side by side so the page opens quickly.
        careers = list(await asyncio.gather(*(row_for(c) for c in institute.career_ids)))
        careers.sort(key=lambda c: (not c.in_my_plan, c.title))
        return PlaceOut(
            id=institute.id,
            kind=institute.kind,
            name=institute.name,
            district=institute.district,
            taluka=institute.taluka,
            state=institute.state,
            lat=institute.point.lat,
            lon=institute.point.lon,
            approximate=institute.approximate,
            courses=institute.courses,
            careers=careers,
            listing=institute.listing,
            source=institute.source,
            checked_at=institute.checked_at,
            directions_url=directions_url(institute.point),
        )

    async def nearby(self, me: Principal, career_ids: list[str], radius_km: float = 60) -> list[CareerNearby]:
        """For each plan path: institutes near the student that lead to it, the nearest one, and how many
        mentors and openings near them cover it. Code only, from the same index-backed queries as the map."""
        _, point = await self.centre(me, None)
        institutes = await self._places.institutes_near(point, radius_km, INSTITUTE_LIMIT)
        mentors = await self._mentors.mentors_near(point, radius_km, MENTOR_LIMIT)
        openings = await self._mentors.openings(career_ids or None)
        out = []
        for career_id in career_ids:
            fitting = [(raw, km) for raw, km in institutes if career_id in raw.get("career_ids", [])]
            nearest = min(fitting, key=lambda x: x[1]) if fitting else None
            out.append(
                CareerNearby(
                    career_id=career_id,
                    institutes=len(fitting),
                    nearest_institute=nearest[0]["name"] if nearest else None,
                    nearest_institute_id=nearest[0]["_id"] if nearest else None,
                    nearest_km=round(nearest[1], 1) if nearest else None,
                    mentors=sum(1 for m, _ in mentors if career_id in m.career_ids),
                    openings=sum(1 for o in openings if career_id in o.career_ids),
                )
            )
        return out

    async def counts(self, me: Principal, near: GeoPoint | None = None, radius_km: float = 40) -> JobCounts:
        return (await self.near_me(me, near, radius_km)).counts


def make_map_service(db: Db) -> MapService:
    return MapService(
        PlaceRepository(db),
        MentorRepository(db),
        ProfileRepository(db),
        CareerRepository(db),
        UserRepository(db),
        jobs=EmployerJobRepository(db),
        costs=make_career_cost_service(db),
    )

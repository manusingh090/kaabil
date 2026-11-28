"""Institutes and district centres for the map. Near queries use the `point` 2dsphere index."""

from __future__ import annotations

from typing import Any

from pymongo import ReplaceOne

from kaabil.models import District, Institute, MissionSite
from kaabil.repositories.mongo import Db
from kaabil.shared.geo import GeoPoint

PIN_FIELDS = {"_id": 1, "kind": 1, "name": 1, "district": 1, "taluka": 1, "point": 1, "approximate": 1,
              "career_ids": 1, "courses": 1}  # fmt: skip
"""What a map pin needs; details are read on tap (`GET /places/{id}`)."""


class PlaceRepository:
    def __init__(self, db: Db) -> None:
        self._places = db[Institute.collection]
        self._districts = db[District.collection]
        self._sites = db[MissionSite.collection]

    async def replace_institutes(self, institutes: list[Institute]) -> int:
        docs = [i.model_dump(by_alias=True, mode="json") for i in institutes]
        if docs:
            await self._places.bulk_write([ReplaceOne({"_id": d["_id"]}, d, upsert=True) for d in docs])
        await self._places.delete_many({"_id": {"$nin": [i.id for i in institutes]}})
        return await self._places.count_documents({})

    async def replace_districts(self, districts: list[District]) -> int:
        docs = [d.model_dump(by_alias=True, mode="json") for d in districts]
        if docs:
            await self._districts.bulk_write([ReplaceOne({"_id": d["_id"]}, d, upsert=True) for d in docs])
        return await self._districts.count_documents({})

    async def replace_mission_sites(self, sites: list[MissionSite]) -> int:
        docs = [s.model_dump(by_alias=True, mode="json") for s in sites]
        if docs:
            await self._sites.bulk_write([ReplaceOne({"_id": d["_id"]}, d, upsert=True) for d in docs])
        await self._sites.delete_many({"_id": {"$nin": [s.id for s in sites]}})
        return await self._sites.count_documents({})

    async def mission_sites_near(
        self, point: GeoPoint, radius_km: float, limit: int = 60
    ) -> list[tuple[MissionSite, float]]:
        """Active mission sites within the radius, nearest first, with the distance in km."""
        pipeline: list[dict[str, Any]] = [
            {
                "$geoNear": {
                    "near": point.model_dump(),
                    "distanceField": "_km",
                    "distanceMultiplier": 0.001,
                    "maxDistance": radius_km * 1000,
                    "query": {"active": True},
                    "spherical": True,
                }
            },
            {"$limit": limit},
        ]
        out = []
        async for raw in await self._sites.aggregate(pipeline):
            km = float(raw.pop("_km"))
            out.append((MissionSite.model_validate(raw), km))
        return out

    async def nearest_mission_site(
        self, mission_id: str, point: GeoPoint
    ) -> tuple[MissionSite, float] | None:
        """This mission's active site nearest to the point, with the distance in metres."""
        pipeline: list[dict[str, Any]] = [
            {
                "$geoNear": {
                    "near": point.model_dump(),
                    "distanceField": "_m",
                    "query": {"mission_id": mission_id, "active": True},
                    "spherical": True,
                }
            },
            {"$limit": 1},
        ]
        async for raw in await self._sites.aggregate(pipeline):
            metres = float(raw.pop("_m"))
            return MissionSite.model_validate(raw), metres
        return None

    async def mission_districts(self, mission_ids: list[str]) -> dict[str, set[str]]:
        """The districts (case-folded) each mission has an active site in; missions with none are left out."""
        out: dict[str, set[str]] = {}
        cursor = self._sites.find(
            {"mission_id": {"$in": mission_ids}, "active": True}, {"mission_id": 1, "district": 1}
        )
        async for raw in cursor:
            out.setdefault(raw["mission_id"], set()).add(str(raw["district"]).casefold())
        return out

    async def mission_site(self, site_id: str) -> MissionSite | None:
        raw = await self._sites.find_one({"_id": site_id})
        return MissionSite.model_validate(raw) if raw else None

    async def institute(self, place_id: str) -> Institute | None:
        raw = await self._places.find_one({"_id": place_id})
        return Institute.model_validate(raw) if raw else None

    async def institutes_near(
        self, point: GeoPoint, radius_km: float, limit: int = 100
    ) -> list[tuple[dict[str, Any], float]]:
        """Pin fields of institutes within the radius, nearest first, with the distance in km."""
        pipeline: list[dict[str, Any]] = [
            {
                "$geoNear": {
                    "near": point.model_dump(),
                    "distanceField": "_km",
                    "distanceMultiplier": 0.001,
                    "maxDistance": radius_km * 1000,
                    "spherical": True,
                }
            },
            {"$limit": limit},
            {"$project": PIN_FIELDS | {"_km": 1}},
        ]
        out = []
        async for raw in await self._places.aggregate(pipeline):
            out.append((raw, float(raw.pop("_km"))))
        return out

    async def count_in_district(self, district: str) -> int:
        return await self._places.count_documents({"district": district})

    async def district(self, name: str) -> District | None:
        raw = await self._districts.find_one({"names": name.strip().casefold()})
        return District.model_validate(raw) if raw else None

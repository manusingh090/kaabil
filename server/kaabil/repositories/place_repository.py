"""Institutes and district centres for the map. Near queries use the `point` 2dsphere index."""

from __future__ import annotations

from typing import Any

from pymongo import ReplaceOne

from kaabil.models import District, Institute
from kaabil.repositories.mongo import Db
from kaabil.shared.geo import GeoPoint

PIN_FIELDS = {"_id": 1, "kind": 1, "name": 1, "district": 1, "taluka": 1, "point": 1, "approximate": 1,
              "career_ids": 1, "courses": 1}  # fmt: skip
"""What a map pin needs; details are read on tap (`GET /places/{id}`)."""


class PlaceRepository:
    def __init__(self, db: Db) -> None:
        self._places = db[Institute.collection]
        self._districts = db[District.collection]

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

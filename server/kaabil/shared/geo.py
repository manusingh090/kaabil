"""Points on the map. Stored as GeoJSON so MongoDB `2dsphere` indexes and `$geoNear` work on them."""

from __future__ import annotations

import math
from typing import Annotated, Literal

from pydantic import Field, field_validator

from kaabil.shared.common import Model

Lat = Annotated[float, Field(ge=-90, le=90)]
Lon = Annotated[float, Field(ge=-180, le=180)]


class GeoPoint(Model):
    """GeoJSON point: `coordinates` are [longitude, latitude] (GeoJSON order, not lat-lon)."""

    type: Literal["Point"] = "Point"
    coordinates: tuple[float, float] = Field(examples=[[74.0, 17.68]])

    @field_validator("coordinates")
    @classmethod
    def _in_range(cls, value: tuple[float, float]) -> tuple[float, float]:
        lon, lat = value
        if not (-180 <= lon <= 180 and -90 <= lat <= 90):
            raise ValueError("coordinates must be [longitude -180..180, latitude -90..90]")
        return value

    @classmethod
    def at(cls, lat: float, lon: float) -> GeoPoint:
        return cls(coordinates=(lon, lat))

    @property
    def lat(self) -> float:
        return self.coordinates[1]

    @property
    def lon(self) -> float:
        return self.coordinates[0]


def km_between(a: GeoPoint, b: GeoPoint) -> float:
    """Great-circle distance in km (haversine), for sorting things that are not in one query."""
    lat1, lon1, lat2, lon2 = map(math.radians, (a.lat, a.lon, b.lat, b.lon))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(h))

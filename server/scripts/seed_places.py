"""Load the map's institutes and district centres.

    uv run --env-file .env python -m scripts.seed_places      # scripts/data/places.json + districts.json

Every entry is validated first; one bad entry stops the load. Institutes missing from the file are removed.
Safe to re-run; no restart needed.
"""

from __future__ import annotations

import asyncio
import json
import re
from datetime import date
from pathlib import Path

from kaabil.core.config import load_settings
from kaabil.models import District, Institute
from kaabil.repositories.mongo import connect, ensure_indexes
from kaabil.repositories.place_repository import PlaceRepository
from kaabil.shared.geo import GeoPoint

DATA = Path(__file__).resolve().parent / "data"


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.casefold()).strip("_")


def read_places(path: Path = DATA / "places.json") -> list[Institute]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    checked = date.fromisoformat(raw["checked_at"])
    out = []
    for p in raw["places"]:
        out.append(
            Institute(
                id=p["id"],
                kind=p["kind"],
                name=p["name"],
                district=p["district"],
                taluka=p.get("taluka"),
                state=p["state"],
                point=GeoPoint.at(p["lat"], p["lon"]),
                approximate=p.get("approximate", True),
                courses=p.get("courses", []),
                career_ids=p.get("career_ids", []),
                listing=p.get("listing", ""),
                source="Approximate location from public maps; usual courses for this kind of institute. "
                f"Confirm on {p.get('listing', 'the official listing')}.",
                checked_at=checked,
            )
        )
    return out


def read_districts(path: Path = DATA / "districts.json") -> list[District]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [
        District(
            id=_slug(f"{d['state']} {d['name']}"),
            name=d["name"],
            state=d["state"],
            point=GeoPoint.at(d["lat"], d["lon"]),
            names=sorted({d["name"].casefold(), *(a.casefold() for a in d.get("aliases", []))}),
            source=raw.get("source", ""),
        )
        for d in raw["districts"]
    ]


async def seed() -> tuple[int, int]:
    institutes, districts = read_places(), read_districts()
    settings = load_settings()
    client = connect(settings.mongo_url)
    try:
        db = client[settings.mongo_db]
        await ensure_indexes(db)
        repo = PlaceRepository(db)
        return await repo.replace_institutes(institutes), await repo.replace_districts(districts)
    finally:
        await client.close()


if __name__ == "__main__":
    places, districts = asyncio.run(seed())
    print(f"{places} institutes and {districts} district centres on the map")

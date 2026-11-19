"""Load the checked career catalogue into MongoDB (Plan my path reads it from there).

    uv run --env-file .env python -m scripts.seed_careers                 # scripts/data/careers.json
    uv run --env-file .env python -m scripts.seed_careers path/to/careers.json

Every path is validated first (kaabil/shared/careers.py); one bad entry stops the whole load, so the
database never holds half a catalogue. Paths missing from the file are removed. Restart the API after
seeding: the graph loads the catalogue once at start.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from kaabil.core.config import load_settings
from kaabil.repositories.career_repository import CareerRepository
from kaabil.repositories.mongo import connect, ensure_indexes
from kaabil.shared.careers import Catalogue

DEFAULT = Path(__file__).resolve().parent / "data" / "careers.json"


def read_catalogue(path: Path = DEFAULT) -> Catalogue:
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw.pop("_comment", None)
    for career in raw.get("careers", []):
        career.pop("learn_source", None)  # replaced by `official`, set only for approved syllabi
    return Catalogue.model_validate(raw)


async def seed(path: Path = DEFAULT) -> int:
    catalogue = read_catalogue(path)
    settings = load_settings()
    client = connect(settings.mongo_url)
    try:
        db = client[settings.mongo_db]
        await ensure_indexes(db)
        return await CareerRepository(db).replace_catalogue(catalogue)
    finally:
        await client.close()


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT
    print(f"{asyncio.run(seed(target))} careers in the catalogue")

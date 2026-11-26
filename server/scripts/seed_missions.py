"""Load the Village Missions catalogue into MongoDB.

    uv run --env-file .env python -m scripts.seed_missions                  # scripts/data/missions.json
    uv run --env-file .env python -m scripts.seed_missions path/to/missions.json

Every mission is validated first (kaabil/shared/missions.py); one bad entry stops the whole load.
Missions missing from the file are switched off, not deleted, because students' tasks point at them.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from kaabil.core.config import load_settings
from kaabil.repositories.mission_repository import MissionRepository
from kaabil.repositories.mongo import connect, ensure_indexes
from kaabil.shared.missions import MissionCatalogue

DEFAULT = Path(__file__).resolve().parent / "data" / "missions.json"


def read_missions(path: Path = DEFAULT) -> MissionCatalogue:
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw.pop("_comment", None)
    return MissionCatalogue.model_validate(raw)


async def seed(path: Path = DEFAULT) -> int:
    catalogue = read_missions(path)
    settings = load_settings()
    client = connect(settings.mongo_url)
    try:
        db = client[settings.mongo_db]
        await ensure_indexes(db)
        return await MissionRepository(db).replace_catalogue(catalogue)
    finally:
        await client.close()


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT
    print(f"{asyncio.run(seed(target))} missions in the catalogue")

"""Load the scheme catalogue into MongoDB (Find money reads it from there).

    uv run --env-file .env python -m scripts.seed_schemes                 # scripts/data/schemes.json
    uv run --env-file .env python -m scripts.seed_schemes path/to/schemes.json

Every scheme is validated first (kaabil/shared/schemes.py: criteria must cite real clauses, links must
be official); one bad entry stops the whole load. Schemes missing from the file are removed. Restart
the API after seeding: the graph loads the catalogue once at start.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from kaabil.core.config import load_settings
from kaabil.repositories.mongo import connect, ensure_indexes
from kaabil.repositories.scheme_repository import SchemeRepository
from kaabil.shared.schemes import SchemeCatalogue

DEFAULT = Path(__file__).resolve().parent / "data" / "schemes.json"


def read_schemes(path: Path = DEFAULT) -> SchemeCatalogue:
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw.pop("_comment", None)
    return SchemeCatalogue.model_validate(raw)


async def seed(path: Path = DEFAULT) -> int:
    catalogue = read_schemes(path)
    settings = load_settings()
    client = connect(settings.mongo_url)
    try:
        db = client[settings.mongo_db]
        await ensure_indexes(db)
        return await SchemeRepository(db).replace_catalogue(catalogue)
    finally:
        await client.close()


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT
    print(f"{asyncio.run(seed(target))} schemes in the catalogue")

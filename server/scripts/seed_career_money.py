"""Load cost, payback and salary data for career routes into MongoDB (`GET /careers/{id}/cost` reads it).

    uv run --env-file .env python -m scripts.seed_career_money      # scripts/data/career_money.json
    uv run --env-file .env python -m scripts.seed_career_money path/to/career_money.json

The file is validated first (kaabil/shared/career_money.py: every figure has a source, ranges run low to
high) and every career and route id must exist in the career catalogue (scripts/data/careers.json);
one bad entry stops the whole load. Paths missing from the file are removed. No restart needed: the
API reads this data on each request.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from kaabil.core.config import load_settings
from kaabil.repositories.career_money_repository import CareerMoneyRepository
from kaabil.repositories.mongo import connect, ensure_indexes
from kaabil.shared.career_money import CareerMoneyCatalogue
from scripts.seed_careers import read_catalogue

DEFAULT = Path(__file__).resolve().parent / "data" / "career_money.json"


def read_money(path: Path = DEFAULT, careers_path: Path | None = None) -> CareerMoneyCatalogue:
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw.pop("_comment", None)
    money = CareerMoneyCatalogue.model_validate(raw)
    catalogue = read_catalogue(careers_path) if careers_path else read_catalogue()
    unknown = money.unknown_ids(catalogue)
    if unknown:
        raise ValueError(f"not in the career catalogue: {', '.join(unknown)}")
    return money


async def seed(path: Path = DEFAULT) -> int:
    money = read_money(path)
    settings = load_settings()
    client = connect(settings.mongo_url)
    try:
        db = client[settings.mongo_db]
        await ensure_indexes(db)
        return await CareerMoneyRepository(db).replace_catalogue(money)
    finally:
        await client.close()


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT
    print(f"{asyncio.run(seed(target))} career paths with cost data")

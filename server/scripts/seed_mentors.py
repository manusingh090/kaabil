"""Load the demo mentor network (organisations, mentors with logins and cohorts, openings, demo students).

    uv run --env-file .env python -m scripts.seed_mentors          # scripts/data/mentors.example.json
    uv run --env-file .env python -m scripts.seed_mentors path/to/mentors.json

Mentors log in with their phone and the development code (DEV_OTP); they get the mentor view. Safe to re-run.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from kaabil.core.config import load_settings
from kaabil.repositories.mongo import connect, ensure_indexes
from kaabil.services.mentor_seed import MentorNetwork, seed_mentor_network

DEFAULT = Path(__file__).resolve().parent / "data" / "mentors.example.json"


def read_network(path: Path = DEFAULT) -> MentorNetwork:
    return MentorNetwork.model_validate(json.loads(path.read_text(encoding="utf-8")))


async def seed(path: Path = DEFAULT) -> dict[str, int]:
    network = read_network(path)
    settings = load_settings()
    client = connect(settings.mongo_url)
    try:
        db = client[settings.mongo_db]
        await ensure_indexes(db)
        return await seed_mentor_network(db, network, settings.phone_salt)
    finally:
        await client.close()


if __name__ == "__main__":
    counts = asyncio.run(seed(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT))
    print(", ".join(f"{n} {k}" for k, n in counts.items()))

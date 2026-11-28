"""Load the checked career catalogue into MongoDB (Plan my path reads it from there).

    uv run --env-file .env python -m scripts.seed_careers                 # scripts/data/careers.json
    uv run --env-file .env python -m scripts.seed_careers path/to/careers.json

Every path is validated first (kaabil/shared/careers.py); one bad entry stops the whole load, so the
database never holds half a catalogue. Each path is then embedded with BGE-M3 (`EMBEDDING_*` settings,
the OpenRouter key by default) for Plan my path's vector search; only paths whose text changed are
embedded again, and every vector is made before anything is written. Without an embedder the seed stops
with a message and writes nothing. After writing, it creates the vector index if needed and waits until every
entry is searchable. Paths missing from the file are removed. No restart needed: Plan my
path reads the catalogue on every suggestion.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from kaabil.core.config import load_settings
from kaabil.integrations.embeddings import Embedder
from kaabil.repositories.career_repository import CareerRepository
from kaabil.repositories.mongo import connect, ensure_indexes
from kaabil.repositories.search_indexes import ensure_searchable
from kaabil.services.catalogue_service import SeedResult, seed_careers
from kaabil.services.embedding_service import make_embedder
from kaabil.shared.careers import Catalogue

DEFAULT = Path(__file__).resolve().parent / "data" / "careers.json"
NO_EMBEDDER = (
    "Embeddings are not set up: set OPENROUTER_API_KEY (or EMBEDDING_API_URL and EMBEDDING_API_KEY) in "
    ".env. Nothing was written."
)


def read_catalogue(path: Path = DEFAULT) -> Catalogue:
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw.pop("_comment", None)
    for career in raw.get("careers", []):
        career.pop("learn_source", None)  # replaced by `official`, set only for approved syllabi
    return Catalogue.model_validate(raw)


async def seed(path: Path = DEFAULT, embedder: Embedder | None = None) -> SeedResult:
    """Validate, embed what changed, then write. `embedder` defaults to the one in the settings."""
    catalogue = read_catalogue(path)
    settings = load_settings()
    own = embedder is None
    embedder = embedder or make_embedder(settings.embeddings)
    if embedder is None:
        raise SystemExit(NO_EMBEDDER)
    client = connect(settings.mongo_url)
    try:
        db = client[settings.mongo_db]
        await ensure_indexes(db)
        result = await seed_careers(CareerRepository(db), catalogue, embedder)
        await ensure_searchable(db, "careers")  # usable at once, even before the API has started
        return result
    finally:
        await client.close()
        if own:
            await embedder.aclose()


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT
    result = asyncio.run(seed(target))
    print(f"{result.stored} careers in the catalogue ({result.embedded} embedded again)")

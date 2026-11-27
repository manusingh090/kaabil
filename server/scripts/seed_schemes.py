"""Load the scheme catalogue into MongoDB (Find money reads it from there).

    uv run --env-file .env python -m scripts.seed_schemes                 # scripts/data/schemes.json
    uv run --env-file .env python -m scripts.seed_schemes path/to/schemes.json

Every scheme is validated first (kaabil/shared/schemes.py: criteria must cite real clauses, links must
be official); one bad entry stops the whole load. Each scheme is then embedded with BGE-M3 for the
`schemes_embedding` vector index (only changed text again; all vectors before any write; no embedder
means nothing is written). Schemes missing from the file are removed. Restart the API after seeding:
Find money still loads the scheme list once at start.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from kaabil.core.config import load_settings
from kaabil.integrations.embeddings import Embedder
from kaabil.repositories.mongo import connect, ensure_indexes
from kaabil.repositories.scheme_repository import SchemeRepository
from kaabil.repositories.search_indexes import ensure_searchable
from kaabil.services.catalogue_service import SeedResult, seed_schemes
from kaabil.services.embedding_service import make_embedder
from kaabil.shared.schemes import SchemeCatalogue

DEFAULT = Path(__file__).resolve().parent / "data" / "schemes.json"
NO_EMBEDDER = (
    "Embeddings are not set up: set OPENROUTER_API_KEY (or EMBEDDING_API_URL and EMBEDDING_API_KEY) in "
    ".env. Nothing was written."
)


def read_schemes(path: Path = DEFAULT) -> SchemeCatalogue:
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw.pop("_comment", None)
    return SchemeCatalogue.model_validate(raw)


async def seed(path: Path = DEFAULT, embedder: Embedder | None = None) -> SeedResult:
    """Validate, embed what changed, then write. `embedder` defaults to the one in the settings."""
    catalogue = read_schemes(path)
    settings = load_settings()
    own = embedder is None
    embedder = embedder or make_embedder(settings.embeddings)
    if embedder is None:
        raise SystemExit(NO_EMBEDDER)
    client = connect(settings.mongo_url)
    try:
        db = client[settings.mongo_db]
        await ensure_indexes(db)
        result = await seed_schemes(SchemeRepository(db), catalogue, embedder)
        await ensure_searchable(db, "schemes")  # usable at once, even before the API has started
        return result
    finally:
        await client.close()
        if own:
            await embedder.aclose()


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT
    result = asyncio.run(seed(target))
    print(f"{result.stored} schemes in the catalogue ({result.embedded} embedded again)")

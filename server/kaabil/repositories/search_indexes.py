"""Atlas Vector Search indexes, defined as JSON in `server/vector/`.

`ensure_search_indexes` creates each index, or updates it when its fields changed. Plain MongoDB
(`mongo:8`) has no search, so there it logs once and skips; `mongodb/mongodb-atlas-local` and Atlas
build the index in the background.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pymongo.errors import OperationFailure
from pymongo.operations import SearchIndexModel

from kaabil.models import EMBEDDING_DIM
from kaabil.repositories.mongo import Db

log = logging.getLogger(__name__)

VECTOR_DIR = Path(__file__).resolve().parents[2] / "vector"

NAMESPACE_NOT_FOUND = 26
POLL_S = 0.25

SearchIndexResult = Literal["created", "updated", "unchanged", "skipped"]


@dataclass(frozen=True)
class SearchIndexSpec:
    collection: str
    name: str
    type: Literal["vectorSearch", "search"]
    definition: dict[str, Any]

    def model(self) -> SearchIndexModel:
        return SearchIndexModel(definition=self.definition, name=self.name, type=self.type)


def load_specs(folder: Path = VECTOR_DIR) -> list[SearchIndexSpec]:
    """Every index definition in `folder`, checked so a typo fails at startup, not at query time."""
    specs = []
    for path in sorted(folder.glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        if set(raw) != {"collection", "name", "type", "definition"}:
            raise ValueError(f"{path.name}: needs exactly collection, name, type and definition")
        if raw["type"] not in {"vectorSearch", "search"}:
            raise ValueError(f"{path.name}: type must be vectorSearch or search")
        for field in raw["definition"].get("fields", []):
            if field.get("type") == "vector" and field.get("numDimensions") != EMBEDDING_DIM:
                raise ValueError(f"{path.name}: vector {field.get('path')} must have {EMBEDDING_DIM} dims")
        specs.append(SearchIndexSpec(raw["collection"], raw["name"], raw["type"], raw["definition"]))
    names = [(s.collection, s.name) for s in specs]
    if len(names) != len(set(names)):
        raise ValueError("two search index files use the same collection and name")
    return specs


def _fields(definition: dict[str, Any] | None) -> list[str]:
    """A stable form of the fields, for comparing ours with what the server reports."""
    fields = (definition or {}).get("fields", [])
    return sorted(json.dumps(f, sort_keys=True) for f in fields)


async def search_supported(db: Db) -> bool:
    """Whether this server can hold search indexes (Atlas or atlas-local; not plain mongod)."""
    try:
        await (await db["_search_probe"].list_search_indexes()).to_list()
    except OperationFailure as ex:
        # Some search servers answer "namespace not found" for a missing collection: search works.
        return ex.code == NAMESPACE_NOT_FOUND
    return True


async def _wait_until_dropped(coll: Any, name: str, timeout_s: float = 60.0) -> None:
    """A dropped search index lingers briefly; creating one with the same name before it is gone fails."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout_s
    while await (await coll.list_search_indexes(name)).to_list():
        if loop.time() > deadline:
            raise TimeoutError(f"search index {name} was not dropped within {timeout_s:g} s")
        await asyncio.sleep(0.5)


async def ensure_search_indexes(
    db: Db, specs: list[SearchIndexSpec] | None = None
) -> dict[str, SearchIndexResult]:
    """Create or update every search index. Safe to run at every start; never waits for a build."""
    specs = load_specs() if specs is None else specs
    if not await search_supported(db):
        log.info("MongoDB has no search support; skipping %d vector index(es)", len(specs))
        return {f"{s.collection}.{s.name}": "skipped" for s in specs}
    existing_collections = set(await db.list_collection_names())
    results: dict[str, SearchIndexResult] = {}
    for spec in specs:
        if spec.collection not in existing_collections:
            await db.create_collection(spec.collection)
            existing_collections.add(spec.collection)
        coll = db[spec.collection]
        found = await (await coll.list_search_indexes(spec.name)).to_list()
        key = f"{spec.collection}.{spec.name}"
        if not found:
            await coll.create_search_index(spec.model())
            results[key] = "created"
        elif _fields(found[0].get("latestDefinition")) != _fields(spec.definition):
            # updateSearchIndex has no "type" field, and mongot then reads a vector definition as a
            # text-search one ('"mappings" is required'). Drop it and create it again instead.
            await coll.drop_search_index(spec.name)
            await _wait_until_dropped(coll, spec.name)
            await coll.create_search_index(spec.model())
            results[key] = "updated"
        else:
            results[key] = "unchanged"
        log.info("search index %s: %s", key, results[key])
    return results


async def _poll[T](
    probe: Callable[[], Awaitable[T]], done: Callable[[T], bool], what: str, timeout_s: float
) -> None:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout_s
    while not done(await probe()):
        if loop.time() > deadline:
            raise TimeoutError(f"timed out after {timeout_s:g} s waiting for {what}")
        await asyncio.sleep(POLL_S)


async def ensure_searchable(db: Db, collection: str, timeout_s: float = 120.0) -> bool:
    """Create `collection`'s vector index if needed and wait until every document with a vector is
    searchable, so a seed is usable the moment it finishes, even before the API has ever started.
    Returns False (and waits for nothing) on a MongoDB without search."""
    if not await search_supported(db):
        log.info("MongoDB has no search support; %s is stored but not searchable", collection)
        return False
    spec = next(s for s in load_specs() if s.collection == collection)
    await ensure_search_indexes(db, [spec])
    coll = db[collection]
    expected = await coll.count_documents({"embedding": {"$type": "array"}})

    async def listed() -> list[Mapping[str, Any]]:
        return await (await coll.list_search_indexes(spec.name)).to_list()

    await _poll(listed, lambda found: bool(found) and bool(found[0].get("queryable")), spec.name, timeout_s)
    sample = await coll.find_one({"embedding": {"$type": "array"}}, {"embedding": 1})
    if sample is None:
        return True

    async def hits() -> int:
        query = {
            "index": spec.name,
            "path": "embedding",
            "queryVector": sample["embedding"],
            "numCandidates": max(100, expected * 2),
            "limit": max(1, expected),
        }
        found = await (await coll.aggregate([{"$vectorSearch": query}, {"$project": {"_id": 1}}])).to_list()
        return len(found)

    await _poll(hits, lambda n: n == expected, f"{expected} {collection} in {spec.name}", timeout_s)
    return True

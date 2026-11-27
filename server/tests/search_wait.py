"""Waiting for Atlas Vector Search in tests, without fixed sleeps.

An index is built in the background after it is created, and a write reaches the index a moment after
it is stored. These helpers poll until the index answers what the test needs, up to a time limit.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

import pytest

from kaabil.repositories.mongo import Db
from kaabil.repositories.search_indexes import ensure_search_indexes, load_specs, search_supported

TIMEOUT_S = 120.0
POLL_S = 0.25


async def until[T](probe: Callable[[], Awaitable[T]], done: Callable[[T], bool], what: str) -> T:
    """Call `probe` until `done(result)`; fail with `what` after TIMEOUT_S."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + TIMEOUT_S
    while True:
        result = await probe()
        if done(result):
            return result
        if loop.time() > deadline:
            raise AssertionError(f"timed out after {TIMEOUT_S:g} s waiting for {what}")
        await asyncio.sleep(POLL_S)


async def ready_search(db: Db, collection: str) -> None:
    """Create `collection`'s vector index and wait until every document with a vector is searchable.
    Skips the test on a MongoDB without search (plain mongo:8)."""
    if not await search_supported(db):
        pytest.skip("MongoDB has no search support (plain mongo:8); runs on mongodb-atlas-local")
    spec = next(s for s in load_specs() if s.collection == collection)
    await ensure_search_indexes(db, [spec])
    coll = db[collection]
    expected = await coll.count_documents({"embedding": {"$type": "array"}})
    sample = await coll.find_one({"embedding": {"$type": "array"}})
    assert sample is not None, f"no {collection} with a vector to search"

    async def listed() -> list[Mapping[str, Any]]:
        return await (await coll.list_search_indexes(spec.name)).to_list()

    await until(listed, lambda found: bool(found) and bool(found[0].get("queryable")), f"{spec.name}")

    async def hits() -> int:
        query = {
            "index": spec.name,
            "path": "embedding",
            "queryVector": sample["embedding"],
            "numCandidates": max(100, expected * 2),
            "limit": max(1, expected),
        }
        return len(
            await (await coll.aggregate([{"$vectorSearch": query}, {"$project": {"_id": 1}}])).to_list()
        )

    await until(hits, lambda n: n == expected, f"{expected} {collection} in {spec.name}")

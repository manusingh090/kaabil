"""Waiting for Atlas Vector Search in tests, without fixed sleeps.

An index is built in the background after it is created, and a write reaches the index a moment after
it is stored. These helpers poll until the index answers what the test needs, up to a time limit.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

import pytest

from kaabil.repositories.mongo import Db
from kaabil.repositories.search_indexes import ensure_searchable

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
    if not await ensure_searchable(db, collection, TIMEOUT_S):
        pytest.skip("MongoDB has no search support (plain mongo:8); runs on mongodb-atlas-local")

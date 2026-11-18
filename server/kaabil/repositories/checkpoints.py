"""Own the MongoDB checkpoint client; its async operations run in LangGraph's executor."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, Literal

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.mongodb import MongoDBSaver
from pymongo import MongoClient

CHECKPOINT_COLLECTION = "graph_checkpoints"
WRITES_COLLECTION = "graph_checkpoint_writes"


@asynccontextmanager
async def checkpoint_backend(
    url: str, db_name: str, backend: Literal["mongo", "memory"]
) -> AsyncIterator[BaseCheckpointSaver[Any]]:
    if backend == "memory":
        yield InMemorySaver()
        return
    client: MongoClient[dict[str, Any]] = MongoClient(url, tz_aware=True, serverSelectionTimeoutMS=5000)
    try:
        saver = await asyncio.to_thread(
            MongoDBSaver,
            client,
            db_name=db_name,
            checkpoint_collection_name=CHECKPOINT_COLLECTION,
            writes_collection_name=WRITES_COLLECTION,
        )
        yield saver
    finally:
        await asyncio.to_thread(client.close)

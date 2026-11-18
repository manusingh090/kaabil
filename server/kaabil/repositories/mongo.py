"""MongoDB connection, indexes, and the small helpers every repository uses.

Ids are stored as 24-character hex strings (the `_id` of each document), the same strings the API uses.
"""

from __future__ import annotations

from typing import Any

from bson import ObjectId
from pymongo import AsyncMongoClient, IndexModel
from pymongo.asynchronous.database import AsyncDatabase

from kaabil.models import ALL_DOCUMENTS, Document

Db = AsyncDatabase[dict[str, Any]]


def connect(url: str) -> AsyncMongoClient[dict[str, Any]]:
    """A client for `url`. Times come back timezone-aware (UTC)."""
    return AsyncMongoClient(url, tz_aware=True, serverSelectionTimeoutMS=5000)


async def ensure_indexes(db: Db) -> None:
    """Create every collection's indexes (safe to run at every start)."""
    for doc in ALL_DOCUMENTS:
        if not doc.indexes:
            continue
        models = [
            IndexModel(
                list(index.keys),
                name=index.name,
                unique=index.unique,
                **(
                    {"expireAfterSeconds": index.expire_after_seconds}
                    if index.expire_after_seconds is not None
                    else {}
                ),
                **({"partialFilterExpression": index.partial_filter} if index.partial_filter else {}),
            )
            for index in doc.indexes
        ]
        await db[doc.collection].create_indexes(models)


def new_id() -> str:
    return str(ObjectId())


def to_mongo(doc: Document) -> dict[str, Any]:
    return doc.model_dump(by_alias=True, mode="python")

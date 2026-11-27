"""MongoDB connection, indexes, and the small helpers every repository uses.

Ids are stored as 24-character hex strings (the `_id` of each document), the same strings the API uses.
"""

from __future__ import annotations

from typing import Any

from bson import ObjectId
from pymongo import AsyncMongoClient, IndexModel
from pymongo.asynchronous.database import AsyncDatabase

from kaabil.models import ALL_DOCUMENTS, Document, Index

Db = AsyncDatabase[dict[str, Any]]


def connect(url: str) -> AsyncMongoClient[dict[str, Any]]:
    """A client for `url`. Times come back timezone-aware (UTC)."""
    return AsyncMongoClient(url, tz_aware=True, serverSelectionTimeoutMS=5000)


def index_model(index: Index) -> IndexModel:
    """The pymongo form of a declared index. Geo indexes use `("place", "2dsphere")` as a key."""
    return IndexModel(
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


async def ensure_indexes(db: Db, documents: tuple[type[Document], ...] = ALL_DOCUMENTS) -> None:
    """Create every collection's indexes (safe to run at every start). Search indexes are separate:
    see `search_indexes.ensure_search_indexes`."""
    for doc in documents:
        if doc.indexes:
            await db[doc.collection].create_indexes([index_model(index) for index in doc.indexes])


def new_id() -> str:
    return str(ObjectId())


def to_mongo(doc: Document) -> dict[str, Any]:
    return doc.model_dump(by_alias=True, mode="python")

"""Base classes for MongoDB documents.

Each document class names its collection and its indexes. The index specs are plain data so the
database layer can create them later with pymongo, e.g. `IndexModel(spec.keys, unique=spec.unique, ...)`.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field

from kaabil.shared.common import ObjectIdStr, utcnow

EMBEDDING_DIM = 1024
"""BGE-M3 dense vectors."""

Embedding = Annotated[list[float], Field(min_length=EMBEDDING_DIM, max_length=EMBEDDING_DIM)]

IndexDirection = Literal[1, -1, "2dsphere", "text"]


class Index(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    keys: tuple[tuple[str, IndexDirection], ...]
    unique: bool = False
    expire_after_seconds: int | None = Field(None, ge=0, description="TTL index")
    partial_filter: dict[str, Any] | None = None


class Document(BaseModel):
    """A MongoDB document. `id` is stored as `_id`."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    collection: ClassVar[str]
    indexes: ClassVar[tuple[Index, ...]] = ()


class UserDoc(Document):
    """A document whose `_id` is a MongoDB ObjectId."""

    id: ObjectIdStr = Field(alias="_id")
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

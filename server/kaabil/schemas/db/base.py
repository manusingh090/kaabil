"""Base classes for MongoDB documents.

Each document class names its collection and its indexes. The index specs are plain data so the
database layer can create them later with pymongo, e.g. `IndexModel(spec.keys, unique=spec.unique, ...)`.
Vector search indexes are Atlas search indexes and live in `kaabil/vector/indexes.json` instead.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field

from kaabil.schemas.common import ObjectIdStr, Slug, utcnow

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


class CatalogDoc(Document):
    """A catalog document (career, scheme, skill...) whose `_id` is a readable slug.

    Catalog rows are changed only through approved data changes, so they carry a version and
    when they were last checked against the official source.
    """

    id: Slug = Field(alias="_id")
    version: int = Field(1, ge=1)
    last_checked: datetime
    updated_at: datetime = Field(default_factory=utcnow)

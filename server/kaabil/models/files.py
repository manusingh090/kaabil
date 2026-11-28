"""Stored files: what is known about each file. The encrypted bytes live in the file store
(GridFS locally), under the same id."""

from __future__ import annotations

from typing import ClassVar, Literal

from pydantic import Field

from kaabil.models.base import Index, UserDoc
from kaabil.shared.common import ObjectIdStr
from kaabil.shared.files import FileKind


class StoredFile(UserDoc):
    """One uploaded or generated file. Only its owner reads it; "delete my data" removes all of them."""

    collection: ClassVar[str] = "files"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="owner_kind", keys=(("owner_id", 1), ("kind", 1), ("created_at", -1))),
    )

    owner_id: ObjectIdStr
    kind: FileKind
    name: str = Field(min_length=1, max_length=200)
    content_type: str = Field(min_length=3, max_length=100)
    size: int = Field(gt=0, description="Bytes before encryption")
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$", description="Of the plain bytes; checked on every read")
    encryption: Literal["aes-256-gcm"] = "aes-256-gcm"

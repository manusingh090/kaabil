"""Atlas Vector Search index definitions (BGE-M3, 1024 dimensions, cosine).

`indexes.json` holds them in the shape Atlas expects, plus our `collection` and `use` notes. The
database layer creates them with `collection.create_search_index({"name", "type", "definition"})`.
Atlas Local (the `mongodb/mongodb-atlas-local` Docker image) supports the same indexes for development.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

INDEXES_FILE = Path(__file__).with_name("indexes.json")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class VectorField(_Strict):
    type: Literal["vector"]
    path: str
    num_dimensions: int = Field(alias="numDimensions", ge=1)
    similarity: Literal["cosine", "euclidean", "dotProduct"]


class FilterField(_Strict):
    type: Literal["filter"]
    path: str


class Definition(_Strict):
    fields: list[VectorField | FilterField] = Field(min_length=1)


class VectorIndex(_Strict):
    name: str
    collection: str
    type: Literal["vectorSearch"]
    use: str
    definition: Definition


def load_indexes() -> list[VectorIndex]:
    raw = json.loads(INDEXES_FILE.read_text(encoding="utf-8"))
    return [VectorIndex.model_validate(item) for item in raw]

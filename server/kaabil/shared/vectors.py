"""A stored embedding: the vector with the model that made it and the hash of the text it came from."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class TextVector:
    vector: list[float]
    model: str
    hash: str
    """`integrations.embeddings.text_hash` of the embedded text; embed again only when it changes."""

    def fields(self) -> dict[str, Any]:
        """The three fields every embedded document stores."""
        return {"embedding": self.vector, "embedding_model": self.model, "embedding_hash": self.hash}

"""Text embeddings. bge-m3 when installed (pip install -e "server[ml]"), else a hashing embedder.

Career vectors are precomputed (scripts/seed.py) and profile vectors are computed once on save.
Nothing embeds at request time for Career GPS.
"""
from __future__ import annotations

import hashlib
import math
import re
from typing import Protocol

_TOKEN = re.compile(r"[\wऀ-ॿ]+")


class Embedder(Protocol):
    name: str
    dim: int

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class HashEmbedder:
    """Deterministic bag-of-words hashing. Good enough for dev and tests; swap for bge-m3 in the demo."""

    name = "hash-256"
    dim = 256

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._one(t) for t in texts]

    def _one(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for token in _TOKEN.findall((text or "").casefold()):
            digest = hashlib.sha1(token.encode()).digest()
            idx = int.from_bytes(digest[:4], "big") % self.dim
            vec[idx] += 1.0 if digest[4] % 2 == 0 else -1.0
        norm = math.sqrt(sum(v * v for v in vec))
        return [v / norm for v in vec] if norm else vec


class SentenceTransformerEmbedder:
    def __init__(self, model_name: str) -> None:
        from sentence_transformers import SentenceTransformer  # optional dependency

        self._model = SentenceTransformer(model_name)
        self.name = model_name
        self.dim = int(self._model.get_sentence_embedding_dimension())

    def embed(self, texts: list[str]) -> list[list[float]]:
        return self._model.encode(texts, normalize_embeddings=True).tolist()


def build_embedder(provider: str, model_name: str) -> Embedder:
    if provider == "bge-m3":
        return SentenceTransformerEmbedder(model_name)
    return HashEmbedder()

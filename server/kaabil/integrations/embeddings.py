"""Embeddings client: BGE-M3 dense vectors (1024 numbers) from an OpenAI-compatible `/embeddings` API.

HTTP calls only, no logic. OpenRouter serves `baai/bge-m3` at https://openrouter.ai/api/v1/embeddings.

- POST {api_url}/embeddings  JSON {"model", "input": [texts], "encoding_format": "float"}
  returns {"data": [{"index", "embedding"}], "model", "usage"}

Store each vector with the model name and `text_hash(text)`; `is_current` says whether it needs redoing.
"""

from __future__ import annotations

import hashlib
import math
import unicodedata
from collections.abc import Sequence
from types import TracebackType
from typing import Any, Protocol, Self

import httpx

from kaabil.integrations.tracing import trace_span, trace_usage

DEFAULT_DIM = 1024
MAX_INPUT_CHARS = 16_000
"""BGE-M3 reads about 8,000 tokens; longer text is refused rather than cut silently."""


class EmbeddingError(Exception):
    """The embeddings API failed or answered something unusable. `status` is the HTTP status, if any."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class EmbeddingDimensionError(EmbeddingError):
    """A vector came back with the wrong number of values (wrong model or provider)."""


class Embedder(Protocol):
    model: str
    dim: int

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """One vector per text, in the same order."""
        ...

    async def aclose(self) -> None:
        """Release connections (at shutdown)."""
        ...


def normalise_text(text: str) -> str:
    """The form that is embedded and hashed: Unicode NFC, spaces collapsed."""
    return " ".join(unicodedata.normalize("NFC", text).split())


def text_hash(text: str) -> str:
    """sha256 of the normalised text. Save it with the vector; embed again only when it changes."""
    return hashlib.sha256(normalise_text(text).encode("utf-8")).hexdigest()


def is_current(stored_hash: str | None, stored_model: str | None, text: str, model: str) -> bool:
    """Whether a stored vector still matches this text and model."""
    return stored_hash == text_hash(text) and stored_model == model


def _check_inputs(texts: Sequence[str]) -> list[str]:
    clean = [normalise_text(t) for t in texts]
    for i, text in enumerate(clean):
        if not text:
            raise ValueError(f"text {i} is empty")
        if len(text) > MAX_INPUT_CHARS:
            raise ValueError(f"text {i} is longer than {MAX_INPUT_CHARS} characters")
    return clean


class EmbeddingsClient:
    def __init__(
        self,
        api_url: str,
        api_key: str,
        *,
        model: str = "baai/bge-m3",
        dim: int = DEFAULT_DIM,
        batch_size: int = 32,
        timeout_s: float = 30.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not api_url or not api_key:
            raise ValueError("Embeddings need EMBEDDING_API_URL and a key (EMBEDDING_API_KEY)")
        if batch_size < 1:
            raise ValueError("batch_size must be at least 1")
        self.model = model
        self.dim = dim
        self.batch_size = batch_size
        self._http = httpx.AsyncClient(
            base_url=api_url.rstrip("/"),
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout_s,
            transport=transport,
        )

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._http.aclose()

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        clean = _check_inputs(texts)
        vectors: list[list[float]] = []
        for start in range(0, len(clean), self.batch_size):
            vectors.extend(await self._batch(clean[start : start + self.batch_size]))
        return vectors

    async def _batch(self, texts: list[str]) -> list[list[float]]:
        with trace_span(
            "embeddings",
            run_type="tool",
            inputs={"count": len(texts), "chars": sum(len(t) for t in texts)},
            metadata={"ls_provider": "embeddings", "ls_model_name": self.model},
        ) as span:
            body = await self._post({"model": self.model, "input": texts, "encoding_format": "float"})
            trace_usage(span, body)
        return self._vectors(body, len(texts))

    async def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            response = await self._http.post("/embeddings", json=payload)
        except httpx.TimeoutException as ex:
            raise EmbeddingError("Embeddings API timed out") from ex
        except httpx.HTTPError as ex:
            raise EmbeddingError(f"Embeddings API could not be reached: {type(ex).__name__}") from ex
        if response.status_code >= 400:
            raise EmbeddingError(
                f"Embeddings API answered {response.status_code}", status=response.status_code
            )
        try:
            body = response.json()
        except ValueError as ex:
            raise EmbeddingError("Embeddings API answered with something that is not JSON") from ex
        if not isinstance(body, dict):
            raise EmbeddingError("Embeddings API answer is not an object")
        if "error" in body:  # some gateways answer 200 with an error body
            raise EmbeddingError("Embeddings API answered with an error")
        return body

    def _vectors(self, body: dict[str, Any], expected: int) -> list[list[float]]:
        data = body.get("data")
        if not isinstance(data, list) or len(data) != expected:
            raise EmbeddingError(f"Embeddings API returned {len(data or [])} vectors for {expected} texts")
        by_index: dict[int, list[float]] = {}
        for item in data:
            index = item.get("index") if isinstance(item, dict) else None
            vector = item.get("embedding") if isinstance(item, dict) else None
            if not isinstance(index, int) or not 0 <= index < expected or index in by_index:
                raise EmbeddingError("Embeddings API returned a bad or repeated index")
            if not isinstance(vector, list):
                raise EmbeddingError("Embeddings API returned a vector that is not a list of numbers")
            if len(vector) != self.dim:
                raise EmbeddingDimensionError(
                    f"Embeddings API returned {len(vector)} numbers, expected {self.dim} ({self.model})"
                )
            if not all(isinstance(x, int | float) and math.isfinite(x) for x in vector):
                raise EmbeddingError("Embeddings API returned a vector with values that are not numbers")
            by_index[index] = [float(x) for x in vector]
        return [by_index[i] for i in range(expected)]


class FakeEmbedder:
    """Deterministic unit vectors from the text's hash, for tests and offline work. No network.

    The same text always gives the same vector; different texts give unrelated vectors, so it shows
    plumbing, not meaning. Tests that need "these two mean the same" can pass `same_as`.
    """

    def __init__(
        self, model: str = "fake/bge-m3", dim: int = DEFAULT_DIM, same_as: dict[str, str] | None = None
    ) -> None:
        self.model = model
        self.dim = dim
        self.same_as = {normalise_text(k): normalise_text(v) for k, v in (same_as or {}).items()}
        self.calls: list[list[str]] = []

    def vector(self, text: str) -> list[float]:
        text = normalise_text(text)
        text = self.same_as.get(text, text)
        values: list[float] = []
        counter = 0
        while len(values) < self.dim:
            digest = hashlib.sha256(f"{counter}:{text}".encode()).digest()
            values.extend((b - 127.5) / 127.5 for b in digest)
            counter += 1
        values = values[: self.dim]
        norm = math.sqrt(sum(v * v for v in values))
        return [v / norm for v in values]

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        clean = _check_inputs(texts)
        self.calls.append(clean)
        return [self.vector(t) for t in clean]

    async def aclose(self) -> None:
        return None

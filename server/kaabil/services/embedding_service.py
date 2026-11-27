"""Builds the embeddings client from settings. Unconfigured means off: callers get None and skip
vector work (Plan my path then takes career candidates in catalogue order, and seeding refuses)."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from kaabil.core.config import EmbeddingSettings
from kaabil.integrations.embeddings import Embedder, EmbeddingsClient

logger = logging.getLogger(__name__)


def make_embedder(settings: EmbeddingSettings) -> Embedder | None:
    """The client, or None when EMBEDDING_API_URL or the key is missing. Close it with `aclose()`."""
    if not settings.configured:
        return None
    assert settings.api_url is not None and settings.api_key is not None
    return EmbeddingsClient(
        settings.api_url,
        settings.api_key,
        model=settings.model,
        dim=settings.dim,
        batch_size=settings.batch_size,
        timeout_s=settings.timeout_s,
    )


@asynccontextmanager
async def embedding_runtime(settings: EmbeddingSettings) -> AsyncIterator[Embedder | None]:
    """One embeddings client for the app's lifetime, closed at shutdown."""
    embedder = make_embedder(settings)
    if embedder is None:
        logger.warning("Embeddings are off (EMBEDDING_API_URL or key missing): no career vector search")
    try:
        yield embedder
    finally:
        if embedder is not None:
            await embedder.aclose()

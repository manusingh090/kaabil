"""Builds the embeddings client from settings. Unconfigured means off: callers get None and skip
vector work (the plain catalogue order still works)."""

from __future__ import annotations

from kaabil.core.config import EmbeddingSettings
from kaabil.integrations.embeddings import EmbeddingsClient


def make_embedder(settings: EmbeddingSettings) -> EmbeddingsClient | None:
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

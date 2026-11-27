"""The student's profile as a BGE-M3 vector, for Plan my path's vector search (and later mentors).

Made when Know me saves the profile or the student edits it. If that fails (embeddings off, slow or
down) the profile still saves; Plan my path embeds on demand when the vector is missing or stale.
Never logs the profile text.
"""

from __future__ import annotations

import asyncio
import logging

from kaabil.integrations.embeddings import Embedder, EmbeddingError, is_current, normalise_text, text_hash
from kaabil.models import Profile
from kaabil.repositories.profile_repository import ProfileRepository
from kaabil.shared.domain import ProfileFields
from kaabil.shared.vectors import TextVector

logger = logging.getLogger(__name__)

EMBED_TIMEOUT_S = 10.0
"""A save or a chat turn waits at most this long for the vector; after that it goes on without it."""


def profile_embed_text(fields: ProfileFields) -> str:
    """Interests, skills, goals and daily life, labelled so the model reads each part for what it is.
    Empty when the profile has none of them."""
    parts = [
        ("Interests", "; ".join(fields.interests)),
        ("Skills", "; ".join(fields.skills)),
        ("Goals", "; ".join(fields.goals)),
        ("Daily life", fields.daily_life or ""),
    ]
    return normalise_text(" ".join(f"{label}: {value}." for label, value in parts if value.strip()))


def profile_text_hash(fields: ProfileFields) -> str | None:
    """Hash of the embedding text, given to the repository so a vector of unchanged text is kept."""
    text = profile_embed_text(fields)
    return text_hash(text) if text else None


class ProfileVectors:
    def __init__(
        self, profiles: ProfileRepository, embedder: Embedder | None, timeout_s: float = EMBED_TIMEOUT_S
    ) -> None:
        self._profiles = profiles
        self._embedder = embedder
        self._timeout_s = timeout_s

    async def _embed(self, text: str) -> list[float] | None:
        if self._embedder is None or not text:
            return None
        try:
            vectors = await asyncio.wait_for(self._embedder.embed([text]), self._timeout_s)
        except (EmbeddingError, ValueError, TimeoutError) as exc:
            logger.warning(
                "Profile embedding failed (%s); it is made again when next needed", type(exc).__name__
            )
            return None
        return vectors[0]

    async def refresh(self, profile: Profile) -> list[float] | None:
        """The profile's vector: the stored one when current, else a new one, saved on the profile.
        None when there is no text to embed or embedding failed (logged; the caller goes on)."""
        text = profile_embed_text(profile.fields)
        if not text or self._embedder is None:
            return None
        model = self._embedder.model
        if profile.embedding is not None and is_current(
            profile.embedding_hash, profile.embedding_model, text, model
        ):
            return profile.embedding
        vector = await self._embed(text)
        if vector is not None:
            # Saved only if the profile was not edited meanwhile; the next search embeds again then.
            await self._profiles.save_embedding(
                profile.student_id, profile.version, TextVector(vector, model, text_hash(text))
            )
        return vector

    async def for_fields(self, student_id: str, fields: ProfileFields) -> list[float] | None:
        """The vector for these fields: the saved profile's (made and stored if missing or stale) when
        they are the saved fields, otherwise embedded for this use only."""
        profile = await self._profiles.get(student_id)
        if profile is not None and profile.fields == fields:
            return await self.refresh(profile)
        return await self._embed(profile_embed_text(fields))

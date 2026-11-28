"""Plan my path's candidate search, backed by MongoDB vector search (`CareerSearch` in shared).

The Career Agent stays free of the database: it gets this object when the graph is built and calls it
each turn, so a re-seed of the catalogue shows at once.
"""

from __future__ import annotations

import logging
from collections.abc import Collection, Sequence

from kaabil.repositories.career_repository import CareerRepository
from kaabil.services.profile_vectors import ProfileVectors
from kaabil.shared.career_search import ScoredCareer
from kaabil.shared.careers import CareerEntry, EntryLevel
from kaabil.shared.domain import ProfileFields

logger = logging.getLogger(__name__)


class CatalogueSearch:
    def __init__(self, careers: CareerRepository, vectors: ProfileVectors) -> None:
        self._careers = careers
        self._vectors = vectors

    async def search(
        self,
        student_id: str,
        fields: ProfileFields,
        levels: Sequence[EntryLevel],
        *,
        limit: int,
        exclude_ids: Collection[str] = (),
        stem: bool | None = None,
    ) -> list[ScoredCareer]:
        vector = await self._vectors.for_fields(student_id, fields)
        if vector is None:
            logger.warning("No profile vector; career candidates come in catalogue order")
        return await self._careers.search(vector, levels, limit=limit, exclude_ids=exclude_ids, stem=stem)

    async def all_active(self) -> list[CareerEntry]:
        return await self._careers.all_active()

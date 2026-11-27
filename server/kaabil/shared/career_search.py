"""How Plan my path finds candidate careers (the seam between the Career Agent and the database).

The Career Agent (integrations) calls a `CareerSearch`; the service layer provides one backed by
MongoDB vector search (`services/career_search.py`), tests provide in-memory ones. Each call reads the
current catalogue, so a re-seed shows at once, without restarting the API.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from typing import Protocol

from kaabil.shared.careers import CareerEntry, EntryLevel
from kaabil.shared.domain import ProfileFields


@dataclass(frozen=True)
class ScoredCareer:
    entry: CareerEntry
    score: float
    """Vector search score: Atlas cosine score, (1 + cosine) / 2, so 0 to 1 and higher is closer.
    0.0 when the search could not rank by meaning (no profile text, or embeddings are off or down)."""


class CareerSearch(Protocol):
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
        """Active careers closest in meaning to the student's profile, best first.

        Hard filters: at least one route enters at one of `levels`; not in `exclude_ids`; and, when
        `stem` is given, `entry.stem` equals it."""
        ...

    async def all_active(self) -> list[CareerEntry]:
        """Every active career, in a stable order (named goals, ruled-out list, empty-catalogue check)."""
        ...

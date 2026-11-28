"""Test stand-ins for Plan my path's career search and for a meaning-aware embedder. No network.

- `ConceptEmbedder`: a tiny embedder that knows a few groups of words with the same meaning ("fixing",
  "mend", "repair"; "phones", "smartphones", "mobile"...). Two texts that share no word but use words
  from the same groups get close vectors, as BGE-M3 would give them. It lets tests check the real
  pipeline (text, embedding, MongoDB `$vectorSearch`, ranking) on a synonym match; it does not test
  how good BGE-M3 itself is.
- `RankedSearch`: an in-memory `CareerSearch` with a ranking the test chooses, so the Career Agent's
  flow can be tested apart from embeddings. It applies the same hard filters as the MongoDB search.
"""

from __future__ import annotations

import math
import re
from collections.abc import Collection, Sequence

from kaabil.integrations.embeddings import DEFAULT_DIM, FakeEmbedder, normalise_text
from kaabil.repositories.career_repository import levels_of
from kaabil.shared.career_search import ScoredCareer
from kaabil.shared.careers import CareerEntry, EntryLevel
from kaabil.shared.domain import ProfileFields

CONCEPTS: tuple[frozenset[str], ...] = tuple(
    frozenset(group.split())
    for group in (
        "phone phones mobile mobiles smartphone smartphones gadget gadgets electronics electronic circuit "
        "circuits soldering speaker",
        "repair repairs repairing fix fixes fixing fixed mend mending servicing",
        "electric electrical electricity electrician wiring wire wires motor motors pump pumps",
        "farm farms farming farmer farmers agriculture crops crop soil",
        "care caring patients patient hospital nurse nursing health elders",
        "accounts accounting accountant tally tax gst audit bookkeeping",
        "computer computers coding programming software apps",
        "teaching teacher teach tuition children students school",
    )
)
NOISE = 0.05
"""A small text-specific part (FakeEmbedder) so no two texts tie."""


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z]+", text.lower())


class ConceptEmbedder:
    def __init__(self, model: str = "test/concepts", dim: int = DEFAULT_DIM) -> None:
        self.model = model
        self.dim = dim
        self.calls: list[list[str]] = []
        self._noise = FakeEmbedder(model, dim)

    def vector(self, text: str) -> list[float]:
        words = _tokens(text)
        values = [NOISE * v for v in self._noise.vector(text)]
        for i, group in enumerate(CONCEPTS):
            values[i] += float(sum(1 for w in words if w in group))
        norm = math.sqrt(sum(v * v for v in values))
        return [v / norm for v in values]

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        clean = [normalise_text(t) for t in texts]
        self.calls.append(clean)
        return [self.vector(t) for t in clean]

    async def aclose(self) -> None:
        return None


class RankedSearch:
    """Paths in the order given by `first` (scores 0.95, 0.94, ...), then the rest of the catalogue in
    its own order at about 0.5, except `last`, which come at the very end. With `flat=True` every path
    scores 0.5, so only the Career Agent's rule points order them; `scores` sets chosen ones exactly."""

    def __init__(
        self,
        catalogue: Sequence[CareerEntry],
        first: Sequence[str] = (),
        last: Sequence[str] = (),
        flat: bool = False,
        scores: dict[str, float] | None = None,
    ) -> None:
        self.catalogue = list(catalogue)
        self.calls: list[dict[str, object]] = []
        ids = [c.id for c in self.catalogue]
        rest = [i for i in ids if i not in first and i not in last]
        self.scores: dict[str, float] = {}
        for n, cid in enumerate(first):
            self.scores[cid] = 0.95 - 0.01 * n
        for n, cid in enumerate(rest):
            self.scores[cid] = 0.5 - 0.0001 * n
        for n, cid in enumerate(last):
            self.scores[cid] = 0.1 - 0.0001 * n
        if flat:
            self.scores = dict.fromkeys(ids, 0.5)
        self.scores |= scores or {}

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
        self.calls.append({"levels": list(levels), "exclude": set(exclude_ids), "stem": stem, "limit": limit})
        hits = [
            ScoredCareer(c, self.scores[c.id])
            for c in self.catalogue
            if set(levels_of(c)) & set(levels)
            and c.id not in exclude_ids
            and (stem is None or c.stem == stem)
        ]
        hits.sort(key=lambda h: -h.score)  # stable: catalogue order among equal scores
        return hits[:limit]

    async def all_active(self) -> list[CareerEntry]:
        return sorted(self.catalogue, key=lambda c: c.id)

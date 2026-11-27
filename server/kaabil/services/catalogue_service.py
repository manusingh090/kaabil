"""Seeding the career and scheme catalogues with their BGE-M3 vectors (used by `scripts/seed_*.py`).

Only text that changed (or was embedded by another model) is embedded again (`text_hash`). Every
vector is made before anything is written, so a failed embedding call leaves the database as it was.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from kaabil.integrations.embeddings import Embedder, is_current, normalise_text, text_hash
from kaabil.repositories.career_repository import CareerRepository
from kaabil.repositories.scheme_repository import SchemeRepository
from kaabil.shared.careers import CareerEntry, Catalogue
from kaabil.shared.schemes import SchemeCatalogue, SchemeEntry
from kaabil.shared.vectors import TextVector


@dataclass(frozen=True)
class SeedResult:
    stored: int
    """Documents in the collection after the seed."""
    embedded: int
    """How many needed a new vector (new or changed text, or another model)."""


def career_text(entry: CareerEntry) -> str:
    """What a path is about, in words a student's profile can be close to."""
    parts = [
        ("Career", entry.title.en),
        ("Sector", entry.sector),
        ("About", entry.summary),
        ("Tags", ", ".join(entry.tags)),
        ("Skills used now", "; ".join(entry.skills_now)),
        ("Learn", "; ".join(entry.learn)),
    ]
    return normalise_text(" ".join(f"{label}: {value}." for label, value in parts if value.strip()))


def scheme_text(entry: SchemeEntry) -> str:
    place = "central scheme" if entry.level == "central" else f"state scheme, {entry.state or 'one state'}"
    parts = [
        ("Scheme", f"{entry.name} ({entry.short_name})"),
        ("Level", place),
        ("About", entry.summary),
        ("Benefit", entry.benefit),
        ("Who can apply", "; ".join(c.text for c in entry.criteria)),
    ]
    return normalise_text(" ".join(f"{label}: {value}." for label, value in parts if value.strip()))


async def new_vectors(
    embedder: Embedder, texts: Mapping[str, str], stored: Mapping[str, tuple[str | None, str | None]]
) -> dict[str, TextVector]:
    """Vectors for the ids whose stored vector is missing or no longer matches their text and model."""
    todo = [
        key
        for key, text in texts.items()
        if not (key in stored and is_current(stored[key][0], stored[key][1], text, embedder.model))
    ]
    if not todo:
        return {}
    vectors = await embedder.embed([texts[key] for key in todo])
    return {
        key: TextVector(vector, embedder.model, text_hash(texts[key]))
        for key, vector in zip(todo, vectors, strict=True)
    }


async def seed_careers(careers: CareerRepository, catalogue: Catalogue, embedder: Embedder) -> SeedResult:
    texts = {entry.id: career_text(entry) for entry in catalogue.careers}
    vectors = await new_vectors(embedder, texts, await careers.vector_state())
    return SeedResult(await careers.replace_catalogue(catalogue, vectors), len(vectors))


async def seed_schemes(
    schemes: SchemeRepository, catalogue: SchemeCatalogue, embedder: Embedder
) -> SeedResult:
    texts = {entry.id: scheme_text(entry) for entry in catalogue.schemes}
    vectors = await new_vectors(embedder, texts, await schemes.vector_state())
    return SeedResult(await schemes.replace_catalogue(catalogue, vectors), len(vectors))

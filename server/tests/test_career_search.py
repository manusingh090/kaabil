"""Career vector search against MongoDB (mongodb-atlas-local): seeding with vectors, the hard filters,
and a synonym match. Embeddings come from test embedders (no network)."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path
from typing import Any

import pytest

from kaabil.integrations.embeddings import EmbeddingError, FakeEmbedder
from kaabil.repositories.career_repository import CareerRepository, levels_of
from kaabil.repositories.mongo import Db, connect, ensure_indexes
from kaabil.repositories.scheme_repository import SchemeRepository
from kaabil.services.catalogue_service import career_text, scheme_text, seed_careers, seed_schemes
from kaabil.services.profile_vectors import profile_embed_text
from kaabil.shared.careers import Catalogue
from kaabil.shared.domain import ProfileFields
from scripts.seed_careers import read_catalogue
from scripts.seed_schemes import read_schemes
from tests.career_fakes import ConceptEmbedder
from tests.conftest import MONGO_URL
from tests.search_wait import ready_search, until

ALL_LEVELS = sorted({level for c in read_catalogue().careers for level in levels_of(c)})


def run_db[T](db_name: str, work: Callable[[Db], Awaitable[T]]) -> T:
    async def go() -> T:
        client = connect(MONGO_URL)
        try:
            db = client[db_name]
            await ensure_indexes(db)
            return await work(db)
        finally:
            await client.close()

    return asyncio.run(go())


def words(text: str) -> set[str]:
    return {w.strip(".,;:()").lower() for w in text.split()}


def test_a_profile_finds_a_path_by_meaning_without_sharing_a_word(mongo_db_name: str) -> None:
    """What this proves: the pipeline (career text, embedding, stored vector, `$vectorSearch`, ranking)
    ranks by vector closeness, not by shared words. The student's words share no word with the mobile
    repair path's text, so the old tag word count gave it nothing; the test embedder knows that
    "smartphones" and "phone", "mending" and "repair" mean the same, as BGE-M3 does. It does not test
    how good BGE-M3 itself is."""
    embedder = ConceptEmbedder()
    fields = ProfileFields(interests=["smartphones", "circuits"], skills=["mending"])
    student_words = {w for value in [*fields.interests, *fields.skills] for w in words(value)}
    mobile_repair = next(c for c in read_catalogue().careers if c.id == "mobile_repair")
    assert not student_words & words(career_text(mobile_repair)), "the check needs no shared word"

    async def work(db: Db) -> list[str]:
        careers = CareerRepository(db)
        await seed_careers(careers, read_catalogue(), embedder)
        await ready_search(db, "careers")
        [vector] = await embedder.embed([profile_embed_text(fields)])
        found = await careers.search(vector, ALL_LEVELS, limit=10)
        assert all(0 <= f.score <= 1 for f in found) and found == sorted(found, key=lambda f: -f.score)
        return [f.entry.id for f in found]

    ids = run_db(mongo_db_name, work)
    assert ids[0] == "mobile_repair", ids
    for unrelated in ("accountant", "dairy_livestock", "nurse", "upsc_civil_services"):
        assert unrelated not in ids[:3]


def test_hard_filters_levels_stem_active_and_excluded(mongo_db_name: str) -> None:
    embedder = FakeEmbedder()

    async def work(db: Db) -> None:
        careers = CareerRepository(db)
        await seed_careers(careers, read_catalogue(), embedder)
        await db["careers"].update_one({"_id": "nurse"}, {"$set": {"active": False}})
        await ready_search(db, "careers")
        [vector] = await embedder.embed(["anything"])

        only_pcb = await careers.search(vector, ["class_12_pcb"], limit=59)
        assert {f.entry.id for f in only_pcb} == {"lab_technician"}, "nurse is inactive"
        graduate = await careers.search(vector, ["graduate"], limit=59)
        assert graduate and all("graduate" in levels_of(f.entry) for f in graduate)
        assert "nurse" not in {c.id for c in await careers.all_active()}

        non_stem = await careers.search(vector, ALL_LEVELS, limit=59, stem=False)
        assert non_stem and not any(f.entry.stem for f in non_stem)
        everything = await careers.search(vector, ALL_LEVELS, limit=59)
        assert len(everything) == 58
        top = [f.entry.id for f in everything[:5]]
        fewer = await careers.search(vector, ALL_LEVELS, limit=5, exclude_ids=top[:2])
        assert [f.entry.id for f in fewer] == [f.entry.id for f in everything[2:7]], "limit still holds"
        assert await careers.search(vector, [], limit=5) == []

        plain = await careers.search(None, ["graduate"], limit=3)
        assert [f.score for f in plain] == [0.0, 0.0, 0.0], "no vector: catalogue order, no score"

    run_db(mongo_db_name, work)


def test_reseeding_embeds_only_changed_text(mongo_db_name: str) -> None:
    async def work(db: Db) -> None:
        careers = CareerRepository(db)
        catalogue = read_catalogue()
        embedder = FakeEmbedder()
        first = await seed_careers(careers, catalogue, embedder)
        assert (first.stored, first.embedded, len(embedder.calls)) == (59, 59, 1)

        again = await seed_careers(careers, catalogue, embedder)
        assert (again.stored, again.embedded, len(embedder.calls)) == (59, 0, 1), "nothing embedded again"

        changed = catalogue.model_copy(deep=True)
        changed.careers[0].summary = "Wires houses, farms and shops in the district."
        third = await seed_careers(careers, changed, embedder)
        assert third.embedded == 1 and embedder.calls[-1] == [career_text(changed.careers[0])]
        raw = await db["careers"].find_one({"_id": changed.careers[0].id})
        assert raw is not None and raw["embedding"] == embedder.vector(career_text(changed.careers[0]))

        other_model = FakeEmbedder(model="fake/other")
        assert (await seed_careers(careers, changed, other_model)).embedded == 59, "a new model: all again"

    run_db(mongo_db_name, work)


class BrokenEmbedder(FakeEmbedder):
    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        raise EmbeddingError("Embeddings API answered 503", status=503)


def test_a_failed_embedding_writes_nothing(mongo_db_name: str) -> None:
    async def work(db: Db) -> int:
        with pytest.raises(EmbeddingError):
            await seed_careers(CareerRepository(db), read_catalogue(), BrokenEmbedder())
        with pytest.raises(ValueError, match="no embedding"):
            await CareerRepository(db).replace_catalogue(read_catalogue(), {})
        return await db["careers"].count_documents({})

    assert run_db(mongo_db_name, work) == 0


def test_the_seed_script_stops_without_an_embedder(
    mongo_db_name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts import seed_careers as script

    for key in ("OPENROUTER_API_KEY", "EMBEDDING_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("MONGO_URL", MONGO_URL)
    monkeypatch.setenv("MONGO_DB", mongo_db_name)
    with pytest.raises(SystemExit, match="Embeddings are not set up"):
        asyncio.run(script.seed())

    async def count(db: Db) -> int:
        return await db["careers"].count_documents({})

    assert run_db(mongo_db_name, count) == 0


def test_the_seed_script_stores_vectors(mongo_db_name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    from scripts import seed_careers as script

    monkeypatch.setenv("MONGO_URL", MONGO_URL)
    monkeypatch.setenv("MONGO_DB", mongo_db_name)
    result = asyncio.run(script.seed(embedder=FakeEmbedder()))
    assert (result.stored, result.embedded) == (59, 59)

    async def check(db: Db) -> dict[str, Any] | None:
        return await db["careers"].find_one({"_id": "software_developer"})

    raw = run_db(mongo_db_name, check)
    assert raw is not None and raw["active"] is True and len(raw["embedding"]) == 1024
    assert raw["levels"] == ["class_10", "class_12", "class_12_pcm_or_pcb"]
    assert raw["embedding_model"] == "fake/bge-m3" and len(raw["embedding_hash"]) == 64


def test_schemes_are_seeded_with_vectors(mongo_db_name: str) -> None:
    async def work(db: Db) -> None:
        schemes = SchemeRepository(db)
        embedder = FakeEmbedder()
        catalogue = read_schemes()
        result = await seed_schemes(schemes, catalogue, embedder)
        assert result.embedded == result.stored == len(catalogue.schemes)
        assert (await seed_schemes(schemes, catalogue, embedder)).embedded == 0
        for entry in catalogue.schemes:
            raw = await db["schemes"].find_one({"_id": entry.id})
            assert raw is not None and raw["active"] is True
            assert raw["embedding"] == embedder.vector(scheme_text(entry))
            assert entry.name in scheme_text(entry)
        assert [s.id for s in await schemes.catalogue()] == sorted(s.id for s in catalogue.schemes)
        await ready_search(db, "schemes")  # the shipped index accepts these documents

    run_db(mongo_db_name, work)


def test_a_reseed_is_searchable_without_a_restart(mongo_db_name: str, tmp_path: Path) -> None:
    """The repository reads current data on every search: a path added by a later seed is found by
    the same objects, with nothing reloaded."""
    embedder = ConceptEmbedder()

    async def work(db: Db) -> None:
        careers = CareerRepository(db)
        await seed_careers(careers, read_catalogue(), embedder)
        await ready_search(db, "careers")
        [vector] = await embedder.embed(["mending smartphones"])

        catalogue = read_catalogue()
        new = catalogue.careers[0].model_copy(
            update={"id": "drone_repair", "summary": "Repair farm spraying drones and their phone apps."}
        )
        await seed_careers(
            careers, Catalogue(version=2, updated="2026-11-27", careers=[*catalogue.careers, new]), embedder
        )

        async def found() -> list[str]:
            return [f.entry.id for f in await careers.search(vector, ALL_LEVELS, limit=60)]

        ids = await until(found, lambda ids: "drone_repair" in ids, "the new path in the index")
        assert len(ids) == 60 and await careers.catalogue_version() == 2

    run_db(mongo_db_name, work)

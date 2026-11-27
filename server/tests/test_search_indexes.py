"""Vector and geo index setup. Vector search itself needs a server with Atlas Search
(`mongodb/mongodb-atlas-local`, as in docker-compose and CI); on plain mongo:8 that test skips."""

import asyncio
import json
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, ClassVar

import pytest

from kaabil.models import EMBEDDING_DIM, Document, Index
from kaabil.repositories.mongo import Db, connect, ensure_indexes, index_model
from kaabil.repositories.search_indexes import (
    SearchIndexSpec,
    ensure_search_indexes,
    load_specs,
    search_supported,
)
from tests.conftest import MONGO_URL


def run_db[T](db_name: str, work: Callable[[Db], Awaitable[T]]) -> T:
    async def go() -> T:
        client = connect(MONGO_URL)
        try:
            return await work(client[db_name])
        finally:
            await client.close()

    return asyncio.run(go())


class Place(Document):
    """A stand-in for the later places, local jobs and mentors collections."""

    collection: ClassVar[str] = "test_places"
    indexes: ClassVar[tuple[Index, ...]] = (Index(name="point_geo", keys=(("point", "2dsphere"),)),)

    name: str
    point: dict[str, Any]


def unit(i: int) -> list[float]:
    vector = [0.0] * EMBEDDING_DIM
    vector[i] = 1.0
    return vector


# ------------------------------------------------------------ no database


def test_shipped_definitions_load() -> None:
    specs = {s.collection: s for s in load_specs()}
    assert set(specs) == {"careers", "schemes", "profiles"}
    for spec in specs.values():
        assert spec.type == "vectorSearch"
        vector = [f for f in spec.definition["fields"] if f["type"] == "vector"]
        assert vector == [
            {"type": "vector", "path": "embedding", "numDimensions": EMBEDDING_DIM, "similarity": "cosine"}
        ]
    assert {"type": "filter", "path": "active"} in specs["careers"].definition["fields"]


def test_wrong_dimension_is_refused(tmp_path: Path) -> None:
    bad = {
        "collection": "careers",
        "name": "x",
        "type": "vectorSearch",
        "definition": {"fields": [{"type": "vector", "path": "embedding", "numDimensions": 768}]},
    }
    (tmp_path / "bad.json").write_text(json.dumps(bad))
    with pytest.raises(ValueError, match="1024"):
        load_specs(tmp_path)


def test_unknown_keys_are_refused(tmp_path: Path) -> None:
    (tmp_path / "bad.json").write_text(json.dumps({"collection": "c", "name": "n", "type": "vectorSearch"}))
    with pytest.raises(ValueError, match="exactly"):
        load_specs(tmp_path)


def test_2dsphere_index_is_declared() -> None:
    model = index_model(Place.indexes[0])
    assert model.document["key"] == {"point": "2dsphere"}
    assert model.document["name"] == "point_geo"


# ------------------------------------------------------------ MongoDB


def test_2dsphere_index_answers_near_queries(mongo_db_name: str) -> None:
    async def work(db: Db) -> list[str]:
        await ensure_indexes(db, (Place,))
        places = db[Place.collection]
        await places.insert_many(
            [
                {"name": "Pune ITI", "point": {"type": "Point", "coordinates": [73.8567, 18.5204]}},
                {"name": "Nagpur ITI", "point": {"type": "Point", "coordinates": [79.0882, 21.1458]}},
            ]
        )
        near = {
            "$near": {"$geometry": {"type": "Point", "coordinates": [73.9, 18.5]}, "$maxDistance": 50_000}
        }
        return [doc["name"] async for doc in places.find({"point": near})]

    assert run_db(mongo_db_name, work) == ["Pune ITI"]


def test_search_indexes_skip_cleanly_without_search(mongo_db_name: str) -> None:
    async def work(db: Db) -> tuple[bool, dict[str, str]]:
        supported = await search_supported(db)
        return supported, dict(await ensure_search_indexes(db))

    supported, results = run_db(mongo_db_name, work)
    if supported:
        pytest.skip("this MongoDB has search; the end-to-end test covers it")
    assert results == {
        "careers.careers_embedding": "skipped",
        "profiles.profiles_embedding": "skipped",
        "schemes.schemes_embedding": "skipped",
    }


def test_vector_search_end_to_end(mongo_db_name: str) -> None:
    """Runs where search exists (CI and docker-compose use mongodb-atlas-local)."""

    async def work(db: Db) -> None:
        if not await search_supported(db):
            pytest.skip("MongoDB has no search support (plain mongo:8); runs on mongodb-atlas-local")
        careers = db["careers"]
        await careers.insert_many(
            [
                {"_id": "electronics_repair", "active": True, "embedding": unit(0)},
                {"_id": "farming", "active": True, "embedding": unit(1)},
                {"_id": "old_path", "active": False, "embedding": unit(0)},
            ]
        )
        spec = next(s for s in load_specs() if s.collection == "careers")
        assert await ensure_search_indexes(db, [spec]) == {"careers.careers_embedding": "created"}
        assert await ensure_search_indexes(db, [spec]) == {"careers.careers_embedding": "unchanged"}

        query: list[dict[str, Any]] = [
            {
                "$vectorSearch": {
                    "index": spec.name,
                    "path": "embedding",
                    "queryVector": unit(0),
                    "numCandidates": 10,
                    "limit": 2,
                    "filter": {"active": True},
                }
            },
            {"$project": {"_id": 1}},
        ]
        deadline = time.monotonic() + 120
        hits: list[str] = []
        while time.monotonic() < deadline:
            found = await (await careers.list_search_indexes(spec.name)).to_list()
            if found and found[0].get("queryable"):
                hits = [doc["_id"] async for doc in await careers.aggregate(query)]
                if len(hits) == 2:
                    break
            await asyncio.sleep(1)
        assert hits[0] == "electronics_repair"
        assert "old_path" not in hits

        changed = SearchIndexSpec(
            spec.collection,
            spec.name,
            spec.type,
            {"fields": [*spec.definition["fields"], {"type": "filter", "path": "entry.work_type"}]},
        )
        assert await ensure_search_indexes(db, [changed]) == {"careers.careers_embedding": "updated"}

    run_db(mongo_db_name, work)

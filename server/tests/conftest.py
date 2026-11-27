"""Shared fixtures. Tests that need MongoDB get a throwaway database and are skipped, with a clear
reason, when MongoDB is not running (start it with `docker compose up -d` in server/)."""

import os
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from pymongo import MongoClient
from pymongo.errors import PyMongoError

MONGO_URL = os.environ.get("MONGO_URL", "mongodb://localhost:27017/?directConnection=true")


def _mongo_running() -> bool:
    try:
        client: MongoClient[dict[str, Any]]
        with MongoClient(MONGO_URL, serverSelectionTimeoutMS=800) as client:
            client.admin.command("ping")
        return True
    except PyMongoError:
        return False


MONGO_UP = _mongo_running()


@pytest.fixture(autouse=True)
def _studies_question(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Most interview tests are about the five questions; the studies question asked before them is
    covered by tests marked `studies`, which run the real flow with it on."""
    from kaabil.integrations.agents import profile_runtime

    monkeypatch.setattr(
        profile_runtime, "ASK_STUDIES", request.node.get_closest_marker("studies") is not None
    )
    monkeypatch.setattr(profile_runtime, "ASK_INTRO", request.node.get_closest_marker("intro") is not None)


@pytest.fixture
def mongo_db_name() -> Iterator[str]:
    """A fresh database name for one test; the database is dropped afterwards."""
    if not MONGO_UP:
        if os.environ.get("CI"):
            pytest.fail(f"MongoDB is not reachable at {MONGO_URL}")
        pytest.skip("MongoDB is not running: `docker compose up -d` in server/")
    name = f"kaabil_test_{uuid.uuid4().hex[:12]}"
    yield name
    client: MongoClient[dict[str, Any]]
    with MongoClient(MONGO_URL) as client:
        client.drop_database(name)

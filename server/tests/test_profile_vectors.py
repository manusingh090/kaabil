"""The profile's vector: made when Know me saves it or the student edits it, kept while the text is the
same, and never in the way of saving (Plan my path makes it later when it is missing)."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator, Sequence
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient

from kaabil.core.config import Settings
from kaabil.integrations.embeddings import EmbeddingError, FakeEmbedder, text_hash
from kaabil.main import create_app
from kaabil.models import Profile
from kaabil.repositories.mongo import connect
from kaabil.repositories.profile_repository import ProfileRepository
from kaabil.services.profile_service import card_from
from kaabil.services.profile_vectors import ProfileVectors, profile_embed_text
from kaabil.shared.domain import ProfileFields
from tests.agent_fakes import FakeApi, story_answers
from tests.conftest import MONGO_URL
from tests.test_chat_api import bearer, install_api, interview, login, send
from tests.test_chat_api import settings as settings


class SwitchEmbedder(FakeEmbedder):
    """A FakeEmbedder that can be made to fail, as when the embeddings API is down."""

    def __init__(self) -> None:
        super().__init__()
        self.down = False

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if self.down:
            raise EmbeddingError("Embeddings API answered 503", status=503)
        return await super().embed(texts)


@pytest.fixture
def embedder(monkeypatch: pytest.MonkeyPatch) -> SwitchEmbedder:
    fake = SwitchEmbedder()
    monkeypatch.setattr("kaabil.services.embedding_service.make_embedder", lambda _settings: fake)
    return fake


@pytest.fixture
def client(
    settings: Settings, embedder: SwitchEmbedder, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    install_api(monkeypatch, FakeApi(story_answers()))
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def stored(settings: Settings) -> dict[str, Any]:
    db_client: MongoClient[dict[str, Any]]
    with MongoClient(MONGO_URL) as db_client:
        raw = db_client[settings.mongo_db]["profiles"].find_one({})
    assert raw is not None
    return raw


def saved_profile(client: TestClient) -> str:
    token: str = login(client)["access_token"]
    thread_id = interview(client, token)
    assert send(client, token, thread_id=thread_id, action="agree").json()["stage"] == "saved"
    return token


def test_profile_text_has_interests_skills_goals_and_daily_life() -> None:
    fields = ProfileFields(
        daily_life="Helps on the farm",
        interests=["electronics"],
        skills=["phone repair", "milking"],
        goals=["own shop"],
        proud_moment="Fixed the school speaker",
    )
    assert profile_embed_text(fields) == (
        "Interests: electronics. Skills: phone repair; milking. Goals: own shop. "
        "Daily life: Helps on the farm."
    )
    assert profile_embed_text(ProfileFields()) == ""


def test_saving_the_profile_embeds_it(
    client: TestClient, settings: Settings, embedder: SwitchEmbedder
) -> None:
    saved_profile(client)
    raw = stored(settings)
    profile = Profile.model_validate(raw)
    text = profile_embed_text(profile.fields)
    assert embedder.calls == [[text]]
    assert raw["embedding"] == embedder.vector(text)
    assert (raw["embedding_model"], raw["embedding_hash"]) == (embedder.model, text_hash(text))


def test_editing_embeds_again_only_when_the_text_changes(
    client: TestClient, settings: Settings, embedder: SwitchEmbedder
) -> None:
    token = saved_profile(client)
    before = stored(settings)
    fields = Profile.model_validate(before).fields

    same = client.patch("/profile/me", json={"fields": fields.model_dump()}, headers=bearer(token))
    assert same.status_code == 200
    assert len(embedder.calls) == 1, "same text: the vector is kept, not made again"
    after_same = stored(settings)
    assert after_same["embedding_hash"] == before["embedding_hash"] and after_same["embedding"] is not None

    changed = fields.model_copy(update={"interests": ["solar panels"]})
    assert (
        client.patch("/profile/me", json={"fields": changed.model_dump()}, headers=bearer(token)).status_code
        == 200
    )
    text = profile_embed_text(changed)
    assert embedder.calls[-1] == [text]
    raw = stored(settings)
    assert raw["embedding_hash"] == text_hash(text) and raw["embedding"] == embedder.vector(text)

    # Facts that leave the five fields alone (here the class) keep the vector too.
    studies = {"course_level": "school", "class_level": 11, "district": "Pune", "state": "Maharashtra"}
    assert client.put("/profile/me/studies", json=studies, headers=bearer(token)).status_code == 200
    assert stored(settings)["embedding_hash"] == text_hash(text) and len(embedder.calls) == 2


def test_a_failed_embedding_never_stops_saving_and_is_made_when_needed(
    client: TestClient, settings: Settings, embedder: SwitchEmbedder
) -> None:
    embedder.down = True
    token = saved_profile(client)
    raw = stored(settings)
    assert raw["status"] == "waiting_teacher" and raw["embedding"] is None

    edited = Profile.model_validate(raw).fields.model_copy(update={"goals": ["teacher"]})
    response = client.patch("/profile/me", json={"fields": edited.model_dump()}, headers=bearer(token))
    assert response.status_code == 200 and stored(settings)["embedding"] is None

    # Embeddings are back: the next search (Plan my path) makes and stores the vector.
    embedder.down = False

    async def search_vector() -> list[float] | None:
        client_ = connect(MONGO_URL)
        try:
            vectors = ProfileVectors(ProfileRepository(client_[settings.mongo_db]), embedder)
            return await vectors.for_fields(raw["student_id"], edited)
        finally:
            await client_.close()

    vector = asyncio.run(search_vector())
    text = profile_embed_text(edited)
    assert vector == embedder.vector(text)
    assert stored(settings)["embedding_hash"] == text_hash(text)
    calls = len(embedder.calls)
    assert asyncio.run(search_vector()) == vector and len(embedder.calls) == calls, "stored, not made again"


def test_a_vector_is_not_saved_over_a_newer_edit(settings: Settings) -> None:
    """The profile changed while its vector was being made: the old text's vector is dropped."""

    async def work() -> dict[str, Any] | None:
        client_ = connect(MONGO_URL)
        try:
            db = client_[settings.mongo_db]
            repo = ProfileRepository(db)

            sid = "665f1c2ab3e4d5f6a7b8c9d1"
            card = card_from("Asha", ProfileFields())
            first = await repo.confirm(sid, ProfileFields(skills=["sewing"]), card, "message-0001")
            await repo.edit(sid, ProfileFields(skills=["welding"]), card)
            fake = FakeEmbedder()
            await ProfileVectors(repo, fake).refresh(first)  # made from the old text, version 1
            return await db["profiles"].find_one({"student_id": sid})
        finally:
            await client_.close()

    raw = asyncio.run(work())
    assert raw is not None and raw["embedding"] is None

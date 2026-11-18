"""The student's profile after the interview: Kaabil Card sharing, editing and deleting."""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient

from kaabil.core.config import Settings
from kaabil.main import create_app
from tests.agent_fakes import FakeApi
from tests.conftest import MONGO_URL
from tests.test_chat_api import bearer, install_api, interview, login, send
from tests.test_chat_api import settings as settings


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> FakeApi:
    from tests.agent_fakes import story_answers

    fake = FakeApi(story_answers() + story_answers())
    install_api(monkeypatch, fake)
    return fake


@pytest.fixture
def client(settings: Settings, api: FakeApi) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def saved_profile(client: TestClient, token: str) -> dict[str, Any]:
    thread_id = interview(client, token)
    response = send(client, token, thread_id=thread_id, action="agree")
    assert response.status_code == 200 and response.json()["stage"] == "saved", response.text
    profile: dict[str, Any] = client.get("/profile/me", headers=bearer(token)).json()
    return profile


def test_card_is_shareable_as_soon_as_the_profile_is_saved(client: TestClient) -> None:
    token = login(client)["access_token"]
    card = saved_profile(client, token)["card"]
    code = card["share_code"]
    assert isinstance(code, str) and len(code) == 8
    public = client.get(f"/cards/{code}")
    assert public.status_code == 200
    assert public.json()["card"]["verified"] is False
    assert public.json()["card"]["strengths"] == ["phone repair"]
    assert "facts" not in public.json() and "student_id" not in public.json()


def test_redoing_the_interview_keeps_the_same_share_code(client: TestClient) -> None:
    token = login(client)["access_token"]
    first = saved_profile(client, token)["card"]["share_code"]
    second = saved_profile(client, token)["card"]["share_code"]
    assert first == second


def test_teacher_verification_shows_on_the_public_card(client: TestClient, settings: Settings) -> None:
    token = login(client)["access_token"]
    code = saved_profile(client, token)["card"]["share_code"]
    # Teacher verification is a later feature; simulate its result in the database.
    db_client: MongoClient[dict[str, Any]]
    with MongoClient(MONGO_URL) as db_client:
        db_client[settings.mongo_db]["profiles"].update_one(
            {"card.share_code": code},
            {"$set": {"status": "verified", "card.verified": True, "card.verified_on": "2026-11-19"}},
        )
    assert client.get(f"/cards/{code}").json()["card"]["verified"] is True


def test_unknown_or_malformed_codes(client: TestClient) -> None:
    assert client.get("/cards/ZZZZZZZZ").status_code == 404
    assert client.get("/cards/abc").status_code == 422

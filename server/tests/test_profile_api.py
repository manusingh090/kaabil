"""The student's profile after the interview: Kaabil Card sharing, editing and deleting."""

from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient
from pymongo.database import Database

from kaabil.core.config import Settings
from kaabil.main import create_app
from kaabil.shared.common import utcnow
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
    assert "verified" not in public.json()["card"], "no one checks the card"
    assert public.json()["card"]["strengths"] == ["phone repair"]
    assert "facts" not in public.json() and "student_id" not in public.json()


def test_redoing_the_interview_keeps_the_same_share_code(client: TestClient) -> None:
    token = login(client)["access_token"]
    first = saved_profile(client, token)["card"]["share_code"]
    second = saved_profile(client, token)["card"]["share_code"]
    assert first == second


def test_a_card_a_teacher_checked_before_still_reads(client: TestClient, settings: Settings) -> None:
    """Profiles saved before 2026-11-28 carry a teacher's check; they read as saved, without it."""
    token = login(client)["access_token"]
    code = saved_profile(client, token)["card"]["share_code"]
    db_client: MongoClient[dict[str, Any]]
    with MongoClient(MONGO_URL) as db_client:
        db_client[settings.mongo_db]["profiles"].update_one(
            {"card.share_code": code},
            {
                "$set": {
                    "status": "verified",
                    "card.verified": True,
                    "card.verified_on": "2026-11-19",
                    "verified_by": "665f1c2ab3e4d5f6a7b8c9d0",
                    "teacher_note": None,
                }
            },
        )
    card = client.get(f"/cards/{code}").json()["card"]
    assert card["strengths"] == ["phone repair"] and "verified" not in card
    mine = client.get("/profile/me", headers=bearer(token)).json()
    assert mine["status"] == "saved" and "teacher_note" not in mine


def test_unknown_or_malformed_codes(client: TestClient) -> None:
    assert client.get("/cards/ZZZZZZZZ").status_code == 404
    assert client.get("/cards/abc").status_code == 422


EDITED = {
    "daily_life": "Helps on the farm and repairs phones after school",
    "interests": ["electronics", "computers"],
    "skills": ["phone repair", "soldering"],
    "goals": ["work with computers"],
    "proud_moment": "Fixed the school speaker before the 15 August function",
}


def test_student_edits_the_profile_and_the_card_follows(client: TestClient, settings: Settings) -> None:
    token = login(client)["access_token"]
    client.patch("/me", headers=bearer(token), json={"name": "Rahul Patil"})
    before = saved_profile(client, token)
    code = before["card"]["share_code"]
    response = client.patch("/profile/me", headers=bearer(token), json={"fields": EDITED})
    assert response.status_code == 200, response.text
    edited = response.json()
    assert edited["fields"]["skills"] == ["phone repair", "soldering"]
    assert edited["status"] == "saved", "the edit shows at once; no one checks it"
    assert edited["card"]["share_code"] == code
    assert edited["card"]["first_name"] == "Rahul"
    assert client.get(f"/cards/{code}").json()["card"]["strengths"] == ["phone repair", "soldering"]


def test_edit_needs_a_saved_profile_and_valid_fields(client: TestClient) -> None:
    token = login(client)["access_token"]
    assert client.patch("/profile/me", headers=bearer(token), json={"fields": EDITED}).status_code == 404
    saved_profile(client, token)
    bad = client.patch("/profile/me", headers=bearer(token), json={"fields": {**EDITED, "caste": "x"}})
    assert bad.status_code == 422
    too_many = client.patch(
        "/profile/me", headers=bearer(token), json={"fields": {**EDITED, "goals": ["a"] * 7}}
    )
    assert too_many.status_code == 422


def leftovers(settings: Settings, student_id: str, thread_ids: list[str]) -> dict[str, int]:
    db_client: MongoClient[dict[str, Any]]
    with MongoClient(MONGO_URL) as db_client:
        db: Database[dict[str, Any]] = db_client[settings.mongo_db]
        return {
            "profiles": db["profiles"].count_documents({"student_id": student_id}),
            "threads": db["threads"].count_documents({"student_id": student_id}),
            "messages": db["messages"].count_documents({"student_id": student_id}),
            "checkpoints": db["graph_checkpoints"].count_documents({"thread_id": {"$in": thread_ids}}),
            "writes": db["graph_checkpoint_writes"].count_documents({"thread_id": {"$in": thread_ids}}),
        }


def test_delete_removes_profile_card_and_conversations(client: TestClient, settings: Settings) -> None:
    identity = login(client)
    token, student_id = identity["access_token"], identity["user"]["id"]
    code = saved_profile(client, token)["card"]["share_code"]
    db_client: MongoClient[dict[str, Any]]
    with MongoClient(MONGO_URL) as db_client:
        thread_ids = [str(t) for t in db_client[settings.mongo_db]["threads"].distinct("_id")]
    assert leftovers(settings, student_id, thread_ids)["checkpoints"] > 0

    assert client.delete("/profile/me", headers=bearer(token)).status_code == 204
    assert leftovers(settings, student_id, thread_ids) == dict.fromkeys(
        ("profiles", "threads", "messages", "checkpoints", "writes"), 0
    )
    assert client.get("/profile/me", headers=bearer(token)).status_code == 404
    assert client.get(f"/cards/{code}").status_code == 404
    assert client.delete("/profile/me", headers=bearer(token)).status_code == 204, "repeating is safe"
    assert client.get("/me", headers=bearer(token)).status_code == 200, "the account itself stays"


def test_after_delete_a_fresh_profile_gets_a_new_card(client: TestClient) -> None:
    token = login(client)["access_token"]
    first = saved_profile(client, token)["card"]["share_code"]
    client.delete("/profile/me", headers=bearer(token))
    second = saved_profile(client, token)["card"]["share_code"]
    assert second != first


def test_delete_waits_for_a_message_in_progress(client: TestClient, settings: Settings) -> None:
    token = login(client)["access_token"]
    thread_id = send(client, token, action="start", button="profile").json()["thread_id"]
    db_client: MongoClient[dict[str, Any]]
    with MongoClient(MONGO_URL) as db_client:
        db_client[settings.mongo_db]["threads"].update_one(
            {"_id": thread_id},
            {"$set": {"lease_token": "busy", "lease_until": utcnow() + timedelta(minutes=1)}},
        )
    response = client.delete("/profile/me", headers=bearer(token))
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "message_in_progress"


def test_only_students_can_delete_a_profile(client: TestClient) -> None:
    assert client.delete("/profile/me").status_code == 401

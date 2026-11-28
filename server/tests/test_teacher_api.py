"""Teacher endpoints (older; the app shows a mentor view since 2026-11-28): classes and join codes, the
students in them, alerts. Profiles are no longer checked. A teacher sees only their own students."""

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

STUDENT = "+919800000001"
TEACHER = "+919800000003"
OTHER_TEACHER = "+919800000004"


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


def make_teacher(client: TestClient, settings: Settings, phone: str = TEACHER) -> str:
    """Log the phone in, make it a teacher (as seed_users does) and return its token."""
    body = login(client, phone)
    with MongoClient[dict[str, Any]](MONGO_URL) as mongo:
        mongo[settings.mongo_db]["users"].update_one(
            {"_id": body["user"]["id"]}, {"$set": {"role": "teacher", "name": "Sunita"}}
        )
    token: str = body["access_token"]
    return token


def new_class(client: TestClient, token: str) -> dict[str, Any]:
    response = client.post(
        "/teacher/classes", json={"name": "B.Com 2", "institution": "Satara College"}, headers=bearer(token)
    )
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def join(client: TestClient, token: str, code: str) -> Any:
    return client.post("/me/class", json={"join_code": code}, headers=bearer(token))


def save_profile(client: TestClient, token: str) -> None:
    thread_id = interview(client, token)
    assert send(client, token, thread_id=thread_id, action="agree").json()["stage"] == "saved"


def test_teacher_makes_a_class_and_a_student_joins_with_its_code(
    client: TestClient, settings: Settings
) -> None:
    teacher = make_teacher(client, settings)
    made = new_class(client, teacher)
    assert len(made["join_code"]) == 6 and made["student_count"] == 0

    student = login(client, STUDENT)["access_token"]
    joined = join(client, student, made["join_code"])
    assert joined.status_code == 200
    assert joined.json()["class_id"] == made["id"]
    assert joined.json()["school_class"] == {"name": "B.Com 2", "institution": "Satara College"}
    assert join(client, student, made["join_code"]).status_code == 200, "joining again is fine"
    assert client.get("/me", headers=bearer(student)).json()["school_class"]["name"] == "B.Com 2"
    assert login(client, STUDENT)["user"]["school_class"]["name"] == "B.Com 2"

    listed = client.get("/teacher/classes", headers=bearer(teacher)).json()
    assert [c["student_count"] for c in listed] == [1]


def test_wrong_code_and_wrong_roles(client: TestClient, settings: Settings) -> None:
    student = login(client, STUDENT)["access_token"]
    assert join(client, student, "ZZZZZZ").json()["error"]["code"] == "class_not_found"
    assert join(client, student, "abc").status_code == 422
    assert client.get("/teacher/alerts", headers=bearer(student)).status_code == 403
    assert client.get("/teacher/profiles", headers=bearer(student)).status_code == 404, (
        "profile checks are gone"
    )
    teacher = make_teacher(client, settings)
    assert join(client, teacher, new_class(client, teacher)["join_code"]).status_code == 403
    assert client.get("/teacher/alerts").status_code == 401


def test_joining_a_class_with_a_saved_profile_alerts_no_one(client: TestClient, settings: Settings) -> None:
    teacher = make_teacher(client, settings)
    student = login(client, STUDENT)["access_token"]
    save_profile(client, student)
    assert join(client, student, new_class(client, teacher)["join_code"]).status_code == 200
    assert client.get("/teacher/alerts", headers=bearer(teacher)).json() == []
    assert client.get("/profile/me", headers=bearer(student)).json()["status"] == "saved"


def test_teacher_sees_the_students_in_the_class_and_one_students_details(
    client: TestClient, settings: Settings
) -> None:
    teacher = make_teacher(client, settings)
    other = make_teacher(client, settings, OTHER_TEACHER)
    school_class = new_class(client, teacher)
    student_body = login(client, STUDENT)
    student, student_id = student_body["access_token"], student_body["user"]["id"]
    late = login(client, "+919800000009")["access_token"]
    assert join(client, late, school_class["join_code"]).status_code == 200
    assert join(client, student, school_class["join_code"]).status_code == 200
    save_profile(client, student)

    listed = client.get("/teacher/students", headers=bearer(teacher))
    assert listed.status_code == 200, listed.text
    rows = {r["student_id"]: r for r in listed.json()}
    assert len(rows) == 2
    row = rows[student_id]
    assert (row["know_me"], row["class_name"], row["path_count"], row["money"]) == (
        "saved",
        "B.Com 2",
        0,
        None,
    )
    assert row["open_alerts"] == 0
    assert row["studies_label"] is None or isinstance(row["studies_label"], str)
    assert {r["know_me"] for r in rows.values()} == {"saved", "not_started"}
    one_class = client.get(f"/teacher/students?class_id={school_class['id']}", headers=bearer(teacher))
    assert len(one_class.json()) == 2

    detail = client.get(f"/teacher/students/{student_id}", headers=bearer(teacher)).json()
    assert detail["fields"]["skills"] == ["phone repair"]
    assert detail["card"]["share_code"] and detail["paths"] == [] and detail["schemes"] == []
    assert detail["alerts"] == []
    assert "facts" not in detail, "private answers never reach the teacher"

    assert client.get("/teacher/students", headers=bearer(other)).json() == []
    assert client.get(f"/teacher/students/{student_id}", headers=bearer(other)).status_code == 404
    wrong = client.get(f"/teacher/students?class_id={school_class['id']}", headers=bearer(other))
    assert wrong.status_code == 404
    assert client.get("/teacher/students", headers=bearer(student)).status_code == 403

"""Teacher view: classes and join codes, checking profiles, alerts. A teacher sees only their own students."""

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
    assert client.get("/teacher/profiles", headers=bearer(student)).status_code == 403
    teacher = make_teacher(client, settings)
    assert join(client, teacher, new_class(client, teacher)["join_code"]).status_code == 403
    assert client.get("/teacher/alerts").status_code == 401


def test_teacher_verifies_a_profile_and_the_card_shows_it(client: TestClient, settings: Settings) -> None:
    teacher = make_teacher(client, settings)
    code = new_class(client, teacher)["join_code"]
    student = login(client, STUDENT)["access_token"]
    assert join(client, student, code).status_code == 200
    save_profile(client, student)

    waiting = client.get("/teacher/profiles", headers=bearer(teacher)).json()
    assert len(waiting) == 1 and waiting[0]["status"] == "waiting_teacher"
    assert waiting[0]["class_name"] == "B.Com 2" and waiting[0]["card"]["strengths"] == ["phone repair"]
    alerts = client.get("/teacher/alerts", headers=bearer(teacher)).json()
    assert [a["kind"] for a in alerts] == ["profile_to_verify"]

    student_id = waiting[0]["student_id"]
    done = client.post(
        f"/teacher/profiles/{student_id}/verify", json={"decision": "verify"}, headers=bearer(teacher)
    )
    assert done.status_code == 200 and done.json()["status"] == "verified"
    assert done.json()["card"]["verified"] is True and done.json()["card"]["verified_on"]

    profile = client.get("/profile/me", headers=bearer(student)).json()
    assert profile["status"] == "verified" and profile["verified_at"]
    share = profile["card"]["share_code"]
    assert client.get(f"/cards/{share}").json()["card"]["verified"] is True
    assert client.get("/teacher/profiles", headers=bearer(teacher)).json() == []
    assert client.get("/teacher/alerts", headers=bearer(teacher)).json() == [], "the alert closes"
    again = client.post(
        f"/teacher/profiles/{student_id}/verify", json={"decision": "verify"}, headers=bearer(teacher)
    )
    assert again.json()["error"]["code"] == "not_waiting"

    edited = client.patch("/profile/me", json={"fields": profile["fields"]}, headers=bearer(student))
    assert edited.json()["status"] == "waiting_teacher" and edited.json()["card"]["verified"] is False
    assert len(client.get("/teacher/profiles", headers=bearer(teacher)).json()) == 1


def test_asking_for_changes_needs_a_note_the_student_then_sees(
    client: TestClient, settings: Settings
) -> None:
    teacher = make_teacher(client, settings)
    student_body = login(client, STUDENT)
    student = student_body["access_token"]
    assert join(client, student, new_class(client, teacher)["join_code"]).status_code == 200
    save_profile(client, student)
    url = f"/teacher/profiles/{student_body['user']['id']}/verify"
    no_note = client.post(url, json={"decision": "request_changes"}, headers=bearer(teacher))
    assert no_note.json()["error"]["code"] == "note_needed"
    asked = client.post(
        url, json={"decision": "request_changes", "note": "Add your tailoring work"}, headers=bearer(teacher)
    )
    assert asked.json()["status"] == "changes_requested"
    profile = client.get("/profile/me", headers=bearer(student)).json()
    assert profile["teacher_note"] == "Add your tailoring work" and profile["card"]["verified"] is False


def test_profile_saved_before_joining_reaches_the_new_teacher(client: TestClient, settings: Settings) -> None:
    teacher = make_teacher(client, settings)
    code = new_class(client, teacher)["join_code"]
    student = login(client, STUDENT)["access_token"]
    save_profile(client, student)
    assert client.get("/teacher/profiles", headers=bearer(teacher)).json() == []
    assert join(client, student, code).status_code == 200
    assert len(client.get("/teacher/profiles", headers=bearer(teacher)).json()) == 1
    alerts = client.get("/teacher/alerts", headers=bearer(teacher)).json()
    assert [a["kind"] for a in alerts] == ["profile_to_verify"]
    closed = client.post(f"/teacher/alerts/{alerts[0]['id']}/close", headers=bearer(teacher))
    assert closed.status_code == 200
    assert client.get("/teacher/alerts", headers=bearer(teacher)).json() == []
    assert client.post(f"/teacher/alerts/{alerts[0]['id']}/close", headers=bearer(teacher)).status_code == 200


def test_a_teacher_cannot_see_or_check_another_teachers_students(
    client: TestClient, settings: Settings
) -> None:
    teacher = make_teacher(client, settings)
    other = make_teacher(client, settings, OTHER_TEACHER)
    new_class(client, other)
    student_body = login(client, STUDENT)
    student = student_body["access_token"]
    assert join(client, student, new_class(client, teacher)["join_code"]).status_code == 200
    save_profile(client, student)
    alert_id = client.get("/teacher/alerts", headers=bearer(teacher)).json()[0]["id"]

    assert client.get("/teacher/profiles", headers=bearer(other)).json() == []
    assert client.get("/teacher/alerts", headers=bearer(other)).json() == []
    verify = client.post(
        f"/teacher/profiles/{student_body['user']['id']}/verify",
        json={"decision": "verify"},
        headers=bearer(other),
    )
    assert verify.json()["error"]["code"] == "student_not_found"
    assert client.post(f"/teacher/alerts/{alert_id}/close", headers=bearer(other)).status_code == 404
    assert client.get("/profile/me", headers=bearer(student)).json()["status"] == "waiting_teacher"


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
        "waiting_teacher",
        "B.Com 2",
        0,
        None,
    )
    assert row["open_alerts"] == 1, "the profile waiting for a check"
    assert row["studies_label"] is None or isinstance(row["studies_label"], str)
    assert {r["know_me"] for r in rows.values()} == {"waiting_teacher", "not_started"}
    one_class = client.get(f"/teacher/students?class_id={school_class['id']}", headers=bearer(teacher))
    assert len(one_class.json()) == 2

    detail = client.get(f"/teacher/students/{student_id}", headers=bearer(teacher)).json()
    assert detail["fields"]["skills"] == ["phone repair"]
    assert detail["card"]["share_code"] and detail["paths"] == [] and detail["schemes"] == []
    assert [a["kind"] for a in detail["alerts"]] == ["profile_to_verify"]
    assert "facts" not in detail, "private answers never reach the teacher"

    assert client.get("/teacher/students", headers=bearer(other)).json() == []
    assert client.get(f"/teacher/students/{student_id}", headers=bearer(other)).status_code == 404
    wrong = client.get(f"/teacher/students?class_id={school_class['id']}", headers=bearer(other))
    assert wrong.status_code == 404
    assert client.get("/teacher/students", headers=bearer(student)).status_code == 403

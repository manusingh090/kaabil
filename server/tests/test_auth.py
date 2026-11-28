"""Login and the logged-in person's own account, through HTTP against a throwaway MongoDB."""

import asyncio
from collections.abc import Iterator
from datetime import timedelta

import jwt
import pytest
from fastapi.testclient import TestClient

from kaabil.core.config import Settings
from kaabil.main import create_app
from kaabil.models import User
from kaabil.repositories.mongo import connect, new_id
from kaabil.repositories.user_repository import UserRepository
from kaabil.services.auth_service import hash_phone
from kaabil.shared.common import utcnow
from tests.conftest import MONGO_URL

RAHUL = "+919800000001"
TEACHER = "+919000100001"


@pytest.fixture
def settings(mongo_db_name: str) -> Settings:
    return Settings(env="test", mongo_url=MONGO_URL, mongo_db=mongo_db_name)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as c:
        yield c


def login(client: TestClient, phone: str = RAHUL, code: str = "1234") -> dict[str, object]:
    response = client.post("/auth/verify", json={"phone": phone, "code": code, "lang": "hi"})
    assert response.status_code == 200, response.text
    body: dict[str, object] = response.json()
    return body


def bearer(token: object) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def seed_teacher(settings: Settings) -> None:
    async def run() -> None:
        mongo = connect(settings.mongo_url)
        try:
            await UserRepository(mongo[settings.mongo_db]).insert(
                User.model_validate(
                    {
                        "_id": new_id(),
                        "role": "teacher",
                        "phone_hash": hash_phone(TEACHER, settings.phone_salt),
                        "phone_last4": TEACHER[-4:],
                        "name": "Sunita",
                    }
                )
            )
        finally:
            await mongo.close()

    asyncio.run(run())


def test_otp_request_sends_nothing_but_answers(client: TestClient) -> None:
    response = client.post("/auth/otp", json={"phone": RAHUL})
    assert response.status_code == 200
    assert response.json()["expires_in_s"] > 0


def test_new_phone_becomes_a_student_and_logs_in_again_as_the_same_one(client: TestClient) -> None:
    first = login(client)
    assert first["is_new"] is True
    user = first["user"]
    assert isinstance(user, dict)
    assert (user["role"], user["lang"], user["phone_last4"], user["is_minor"]) == (
        "student",
        "hi",
        "0001",
        True,
    )
    assert "phone_hash" not in user
    again = login(client)
    assert again["is_new"] is False
    assert isinstance(again["user"], dict) and again["user"]["id"] == user["id"]


def test_a_seeded_teacher_phone_logs_in_as_a_teacher(client: TestClient, settings: Settings) -> None:
    seed_teacher(settings)
    body = login(client, TEACHER)
    assert body["is_new"] is False
    assert isinstance(body["user"], dict) and body["user"]["role"] == "teacher"


def test_wrong_code_is_refused(client: TestClient) -> None:
    response = client.post("/auth/verify", json={"phone": RAHUL, "code": "9999"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "wrong_code"


def test_me_needs_a_valid_token(client: TestClient, settings: Settings) -> None:
    assert client.get("/me").status_code == 401
    assert client.get("/me", headers=bearer("not-a-token")).status_code == 401
    user_id = login(client)["user"]["id"]  # type: ignore[index]
    expired = jwt.encode(
        {"sub": user_id, "exp": utcnow() - timedelta(minutes=1)}, settings.jwt_secret, "HS256"
    )
    response = client.get("/me", headers=bearer(expired))
    assert response.status_code == 401
    assert "expired" in response.json()["error"]["message"]


def test_student_reads_and_updates_their_account(client: TestClient) -> None:
    token = login(client)["access_token"]
    me = client.get("/me", headers=bearer(token)).json()
    assert me["role"] == "student"
    changed = client.patch(
        "/me",
        headers=bearer(token),
        json={"name": "Rahul", "lang": "mr", "birth_year": 2005, "place": {"district": "Pune"}},
    ).json()
    assert (changed["name"], changed["lang"], changed["is_minor"]) == ("Rahul", "mr", False)
    assert changed["place"]["district"] == "Pune"
    bad = client.patch("/me", headers=bearer(token), json={"role": "teacher"})
    assert bad.status_code == 422, "a student must not be able to change their own role"


def test_consent_is_recorded_and_only_for_students(client: TestClient, settings: Settings) -> None:
    token = login(client)["access_token"]
    me = client.post("/me/consent", headers=bearer(token), json={"kind": "voice"}).json()
    assert me["consent_at"] is not None and me["sensitive_consent_at"] is None
    me = client.post("/me/consent", headers=bearer(token), json={"kind": "sensitive_facts"}).json()
    assert me["sensitive_consent_at"] is not None
    seed_teacher(settings)
    teacher_token = login(client, TEACHER)["access_token"]
    response = client.post("/me/consent", headers=bearer(teacher_token), json={"kind": "voice"})
    assert response.status_code == 403


def test_prod_refuses_development_values() -> None:
    with pytest.raises(RuntimeError, match="DEV_OTP"):
        Settings(env="prod", jwt_secret="x" * 40, phone_salt="real-salt").check()
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        Settings(env="prod", jwt_secret="short", phone_salt="real-salt", dev_otp=None).check()
    with pytest.raises(RuntimeError, match="FILE_ENCRYPTION_KEY"):
        Settings(env="prod", jwt_secret="x" * 40, phone_salt="real-salt", dev_otp=None).check()
    key = "A" * 43 + "="  # 32 bytes in URL-safe base64
    Settings(
        env="prod", jwt_secret="x" * 40, phone_salt="real-salt", dev_otp=None, file_encryption_key=key
    ).check()


def test_browser_app_on_localhost_may_call_the_api(client: TestClient) -> None:
    preflight = client.options(
        "/auth/verify",
        headers={"Origin": "http://localhost:53100", "Access-Control-Request-Method": "POST"},
    )
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == "http://localhost:53100"
    other = client.options(
        "/auth/verify", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"}
    )
    assert "access-control-allow-origin" not in other.headers

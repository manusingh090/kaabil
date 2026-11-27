"""Devices and the in-app notification list over HTTP: each person sees and changes only their own."""

import asyncio
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient

from kaabil.core.config import Settings
from kaabil.main import create_app
from kaabil.repositories.mongo import connect
from kaabil.services.notification_service import make_notification_service
from tests.conftest import MONGO_URL

RAHUL = "+919800000001"
PRIYA = "+919800000002"
PARTNER = "+919800000005"


@pytest.fixture
def settings(mongo_db_name: str) -> Settings:
    return Settings(env="test", mongo_url=MONGO_URL, mongo_db=mongo_db_name)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def login(client: TestClient, phone: str) -> tuple[str, dict[str, str]]:
    response = client.post("/auth/verify", json={"phone": phone, "code": "1234", "lang": "en"})
    assert response.status_code == 200, response.text
    body = response.json()
    return body["user"]["id"], {"Authorization": f"Bearer {body['access_token']}"}


def notify_in_app(settings: Settings, user_id: str, keys: list[str]) -> None:
    async def run() -> None:
        mongo = connect(settings.mongo_url)
        try:
            service = make_notification_service(mongo[settings.mongo_db], None)
            for key in keys:
                await service.notify(
                    key=key, kind="mission", channel="in_app", text_key="mission.new", user_id=user_id
                )
        finally:
            await mongo.close()

    asyncio.run(run())


def devices(settings: Settings) -> list[dict[str, Any]]:
    with MongoClient[dict[str, Any]](MONGO_URL) as mongo:
        return list(mongo[settings.mongo_db]["devices"].find({}, {"_id": 0, "user_id": 1, "token": 1}))


def test_register_device_is_idempotent_and_moves_a_token_to_the_new_login(
    client: TestClient, settings: Settings
) -> None:
    rahul, rahul_auth = login(client, RAHUL)
    priya, priya_auth = login(client, PRIYA)
    for _ in range(2):
        response = client.post(
            "/devices", json={"token": "tok:shared-phone", "platform": "android"}, headers=rahul_auth
        )
        assert response.status_code == 200, response.text
        assert response.json()["platform"] == "android"
    assert devices(settings) == [{"user_id": rahul, "token": "tok:shared-phone"}]

    client.post("/devices", json={"token": "tok:shared-phone", "platform": "android"}, headers=priya_auth)
    assert devices(settings) == [{"user_id": priya, "token": "tok:shared-phone"}]

    assert client.delete("/devices/tok:shared-phone", headers=rahul_auth).status_code == 404, (
        "not Rahul's now"
    )
    assert client.delete("/devices/tok:shared-phone", headers=priya_auth).status_code == 204
    assert devices(settings) == []


def test_each_person_lists_and_reads_only_their_own_notifications(
    client: TestClient, settings: Settings
) -> None:
    rahul, rahul_auth = login(client, RAHUL)
    priya, priya_auth = login(client, PRIYA)
    notify_in_app(settings, rahul, [f"mission:new:{rahul}:{i}" for i in range(5)])
    notify_in_app(settings, priya, [f"mission:new:{priya}:0"])

    first = client.get("/notifications?limit=2", headers=rahul_auth).json()
    assert [n["status"] for n in first["items"]] == ["sent", "sent"]
    second = client.get(f"/notifications?limit=2&before={first['next_before']}", headers=rahul_auth).json()
    third = client.get(f"/notifications?limit=2&before={second['next_before']}", headers=rahul_auth).json()
    assert third["next_before"] is None
    ids = [n["id"] for page in (first, second, third) for n in page["items"]]
    assert len(ids) == len(set(ids)) == 5
    assert ids == sorted(ids, reverse=True), "newest first"

    priya_page = client.get("/notifications", headers=priya_auth).json()
    assert len(priya_page["items"]) == 1
    priya_note = priya_page["items"][0]["id"]
    assert client.post(f"/notifications/{priya_note}/read", headers=rahul_auth).status_code == 404

    read = client.post(f"/notifications/{ids[0]}/read", headers=rahul_auth)
    assert read.status_code == 200
    assert read.json()["status"] == "read" and read.json()["read_at"] is not None
    again = client.post(f"/notifications/{ids[0]}/read", headers=rahul_auth).json()
    assert again["read_at"] == read.json()["read_at"], "reading again keeps the first time"
    assert "error" not in again


def test_roles_and_login_are_checked(client: TestClient, settings: Settings) -> None:
    assert client.get("/notifications").status_code == 401
    partner_id, partner_auth = login(client, PARTNER)
    with MongoClient[dict[str, Any]](MONGO_URL) as mongo:
        mongo[settings.mongo_db]["users"].update_one({"_id": partner_id}, {"$set": {"role": "partner"}})
    assert client.get("/notifications", headers=partner_auth).status_code == 403
    assert (
        client.post("/devices", json={"token": "t", "platform": "web"}, headers=partner_auth).status_code
        == 403
    )
    _, rahul_auth = login(client, RAHUL)
    assert client.get("/notifications?limit=0", headers=rahul_auth).status_code == 422
    assert client.get("/notifications?before=nope", headers=rahul_auth).status_code == 422

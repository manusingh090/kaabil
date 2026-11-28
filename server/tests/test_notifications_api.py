"""The in-app notification list over HTTP: each person sees and changes only their own."""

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
            service = make_notification_service(mongo[settings.mongo_db])
            for key in keys:
                await service.notify(
                    key=key, kind="mission", channel="in_app", text_key="mission.new", user_id=user_id
                )
        finally:
            await mongo.close()

    asyncio.run(run())


def test_each_person_lists_and_reads_only_their_own_notifications(
    client: TestClient, settings: Settings
) -> None:
    rahul, rahul_auth = login(client, RAHUL)
    priya, priya_auth = login(client, PRIYA)
    notify_in_app(settings, rahul, [f"mission:new:{rahul}:{i}" for i in range(5)])
    notify_in_app(settings, priya, [f"mission:new:{priya}:0"])

    # 5 mission alerts plus the 2 tips every student always has: pages of 3, 3 and 1.
    first = client.get("/notifications?limit=3", headers=rahul_auth).json()
    assert [n["status"] for n in first["items"]] == ["sent", "sent", "sent"]
    second = client.get(f"/notifications?limit=3&before={first['next_before']}", headers=rahul_auth).json()
    third = client.get(f"/notifications?limit=3&before={second['next_before']}", headers=rahul_auth).json()
    assert third["next_before"] is None
    pages = [n for page in (first, second, third) for n in page["items"]]
    all_ids = [n["id"] for n in pages]
    assert len(all_ids) == len(set(all_ids)) == 7
    assert all_ids == sorted(all_ids, reverse=True), "newest first"
    ids = [n["id"] for n in pages if n["kind"] != "tip"]
    assert len(ids) == 5

    priya_page = client.get("/notifications", headers=priya_auth).json()
    priya_mine = [n for n in priya_page["items"] if n["kind"] != "tip"]
    assert len(priya_mine) == 1 and len(priya_page["items"]) == 3
    priya_note = priya_mine[0]["id"]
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
    _, rahul_auth = login(client, RAHUL)
    assert client.get("/notifications?limit=0", headers=rahul_auth).status_code == 422
    assert client.get("/notifications?before=nope", headers=rahul_auth).status_code == 422


def test_texts_follow_the_reader_language_and_the_bell_counts_unread(
    client: TestClient, settings: Settings
) -> None:
    rahul, auth = login(client, RAHUL)

    async def run() -> None:
        mongo = connect(settings.mongo_url)
        try:
            service = make_notification_service(mongo[settings.mongo_db])
            await service.notify(
                key=f"deadline:pm_usp_csss:{rahul}:2026-11-30:3d",
                kind="deadline",
                channel="in_app",
                text_key="deadline.days_left",
                values={
                    "scheme": "PM-USP Central Sector",
                    "scheme_id": "pm_usp_csss",
                    "days": 3,
                    "closes_on": "30/11/2026",
                },
                user_id=rahul,
            )
            await service.notify(
                key=f"odd:{rahul}", kind="mystery", channel="in_app", text_key="no.such_text", user_id=rahul
            )
        finally:
            await mongo.close()

    asyncio.run(run())
    assert client.get("/notifications/unread-count", headers=auth).json() == {"count": 4}, "with the 2 tips"

    english = {n["text_key"]: n for n in client.get("/notifications", headers=auth).json()["items"]}
    odd, deadline = english["no.such_text"], english["deadline.days_left"]
    assert deadline["text"] == "PM-USP Central Sector closes in 3 days, on 30/11/2026. Apply before then."
    assert deadline["target"] == {"screen": "scheme", "id": "pm_usp_csss"}
    assert odd["text"] == "You have a new alert." and odd["target"] is None

    hindi = next(
        n
        for n in client.get("/notifications?lang=hi", headers=auth).json()["items"]
        if n["text_key"] == "deadline.days_left"
    )
    assert hindi["text"].startswith("PM-USP Central Sector के लिए"), "scheme names are never translated"
    with MongoClient[dict[str, Any]](MONGO_URL) as mongo:
        mongo[settings.mongo_db]["users"].update_one({"_id": rahul}, {"$set": {"lang": "mr"}})
    marathi = client.post(f"/notifications/{deadline['id']}/read", headers=auth).json()
    assert "दिवसांत" in marathi["text"], "without ?lang= the account's language is used"
    assert client.get("/notifications/unread-count", headers=auth).json() == {"count": 3}


def test_every_student_always_has_the_two_tips(client: TestClient, settings: Settings) -> None:
    _, auth = login(client, RAHUL)
    assert client.get("/notifications/unread-count", headers=auth).json() == {"count": 2}
    page = client.get("/notifications?lang=hi", headers=auth).json()["items"]
    tips = {n["text_key"]: n for n in page}
    assert set(tips) == {"tip.know_me", "tip.find_money"}
    assert tips["tip.know_me"]["target"] == {"screen": "know_me", "id": None}
    assert tips["tip.find_money"]["target"] == {"screen": "money", "id": None}
    assert "Kaabil" in tips["tip.know_me"]["text"] and "स्वागत" in tips["tip.know_me"]["text"]
    read = client.post(f"/notifications/{tips['tip.know_me']['id']}/read", headers=auth)
    assert read.status_code == 200
    again = client.get("/notifications", headers=auth).json()["items"]
    assert len(again) == 2, "made once: reading one keeps it, and no copy is made"
    assert client.get("/notifications/unread-count", headers=auth).json() == {"count": 1}

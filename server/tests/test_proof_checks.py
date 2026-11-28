"""Proof Checker: place against the mission's sites, the phone's location, whose photo a reused one is,
the photo's own time zone and GPS accuracy, and the one-line summary."""

from __future__ import annotations

import asyncio
import random
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient
from pymongo.asynchronous.mongo_client import AsyncMongoClient

from kaabil.core.config import Settings
from kaabil.integrations.agents.proof import read_photo
from kaabil.models import MissionSite
from kaabil.repositories.mongo import to_mongo
from kaabil.services.mission_service import (
    MAX_PHONE_ACCURACY_M,
    PhoneSpot,
    backfill_photo_bands,
    place_verdict,
    site_radius,
    usable_phone,
)
from kaabil.shared.geo import GeoPoint
from kaabil.shared.missions import REUSE_DISTANCE, ProofCheck, hash_bands
from tests.conftest import MONGO_URL
from tests.test_chat_api import bearer
from tests.test_chat_api import settings as settings
from tests.test_missions_api import (
    MISSION,
    photo,
    send_photo,
    student_in_class,
    to_sign,
)
from tests.test_missions_api import api as api
from tests.test_missions_api import client as client

SITE = (18.52, 73.858333)
"""The exact spot of the test site; test photos carry this GPS unless told otherwise."""


def add_site(
    settings: Settings, *, approximate: bool = False, radius_m: int = 25, mission: str = MISSION
) -> None:
    site = MissionSite.model_validate(
        {
            "_id": f"{mission}_test_site",
            "mission_id": mission,
            "village": "Limb",
            "district": "Satara",
            "state": "Maharashtra",
            "point": GeoPoint.at(*SITE),
            "radius_m": radius_m,
            "approximate": approximate,
        }
    )
    with MongoClient[dict[str, Any]](MONGO_URL) as mongo:
        mongo[settings.mongo_db]["mission_sites"].insert_one(to_mongo(site))


def send_with_phone(client: TestClient, token: str, data: bytes, **phone: object) -> Any:
    return client.post(
        f"/missions/{MISSION}/proof",
        files={"photo": ("proof.jpg", data, "image/jpeg")},
        data={k: str(v) for k, v in phone.items()},
        headers=bearer(token),
    )


def check_of(client: TestClient, teacher: str) -> dict[str, Any]:
    [review] = to_sign(client, teacher)
    return review


# ---------------------------------------------------------------- pure checks


def test_near_identical_hashes_always_share_a_band() -> None:
    rng = random.Random(7)
    for _ in range(500):
        a = rng.getrandbits(64)
        b = a
        for bit in rng.sample(range(64), rng.randint(0, REUSE_DISTANCE)):
            b ^= 1 << bit
        ha, hb = f"{a:016x}", f"{b:016x}"
        assert set(hash_bands(ha)) & set(hash_bands(hb))
    assert hash_bands("0123456789abcdef") == ["001", "123", "245", "367", "489", "5ab", "6cd", "7ef"]


def test_photo_time_uses_its_own_time_zone_and_gps_accuracy_is_read() -> None:
    new_york = timezone(timedelta(hours=-4))
    taken = datetime(2026, 11, 20, 9, 0, tzinfo=new_york)
    read = read_photo(photo(1, taken_at=taken, offset="-04:00", gps_accuracy=12.5))
    assert read.taken_at == taken
    assert read.gps_accuracy_m == 12.5
    plain = read_photo(photo(1, taken_at=taken))
    assert plain.taken_at == taken, "no offset written: India time, which the helper wrote"
    assert plain.gps_accuracy_m is None


def test_place_verdict_radius_and_phone_accuracy() -> None:
    exact = MissionSite.model_validate(
        {
            "_id": "s",
            "mission_id": MISSION,
            "village": "Limb",
            "district": "Satara",
            "state": "Maharashtra",
            "point": GeoPoint.at(*SITE),
            "radius_m": 25,
            "approximate": False,
        }
    )
    assert site_radius(exact) == 25
    assert site_radius(exact.model_copy(update={"approximate": True})) == 1000
    assert place_verdict(20, 25, None, "photo") == "met"
    assert place_verdict(60, 25, None, "photo") == "not_met"
    assert place_verdict(60, 25, 40, "photo") == "met", "the photo's own accuracy widens the radius"
    assert place_verdict(300, 25, 5000, "photo") == "not_met", "at most 100 m of photo accuracy counts"
    assert place_verdict(800, 25, 900, "phone") == "met"
    assert usable_phone(PhoneSpot(1, 2, MAX_PHONE_ACCURACY_M + 1)) is None
    assert usable_phone(PhoneSpot(1, 2, None)) == PhoneSpot(1, 2, None)


def test_summary_counts_only_serious_findings() -> None:
    calm = ProofCheck(shows_task="met", ai_checked=True, gps="present", camera="x", faces_present=True)
    assert calm.look == "fine" and calm.summary == "Looks fine"
    assert calm.flags() == ["People's faces are visible; the photo is shown only to you and the student"]
    bad = calm.model_copy(update={"shows_task": "not_met", "reused": True})
    assert bad.look == "closely" and bad.summary == "Look closely: 2 things to check"
    echoed = ProofCheck.model_validate({**bad.model_dump(), "summary": "Looks fine", "look": "fine"})
    assert echoed.summary == bad.summary, "a stored or echoed summary is worked out again"


# ---------------------------------------------------------------- place through the API


def test_photo_at_the_site_is_there(client: TestClient, settings: Settings) -> None:
    add_site(settings)
    teacher, student = student_in_class(client, settings)
    assert send_photo(client, student, photo(1)).status_code == 200
    check = check_of(client, teacher)["check"]
    assert (check["place"], check["place_from"], check["site_village"]) == ("met", "photo", "Limb")
    assert check["site_distance_m"] <= 1 and check["site_radius_m"] == 25
    assert check["look"] == "fine" and check["summary"] == "Looks fine"


def test_photo_far_from_the_site_is_flagged(client: TestClient, settings: Settings) -> None:
    add_site(settings)
    teacher, student = student_in_class(client, settings)
    assert send_photo(client, student, photo(1, at=(18.54, 73.858333))).status_code == 200
    review = check_of(client, teacher)
    assert review["check"]["place"] == "not_met"
    assert review["flags"][0] == "The photo was taken 2.2 km from Limb"
    assert review["check"]["summary"] == "Look closely: 1 thing to check"


def test_village_centre_site_counts_the_whole_village(client: TestClient, settings: Settings) -> None:
    add_site(settings, approximate=True)
    teacher, student = student_in_class(client, settings)
    assert send_photo(client, student, photo(1, at=(18.524, 73.858333))).status_code == 200
    review = check_of(client, teacher)
    assert review["check"]["place"] == "met" and review["check"]["site_radius_m"] == 1000
    assert "Taken in Limb; the exact spot for this mission is not set yet" in review["flags"]
    assert review["check"]["look"] == "fine"


def test_phone_location_is_used_when_the_photo_has_none(client: TestClient, settings: Settings) -> None:
    add_site(settings)
    teacher, student = student_in_class(client, settings)
    sent = send_with_phone(client, student, photo(1, gps=False), lat=18.60, lng=73.858333, accuracy_m=20)
    assert sent.status_code == 200, sent.text
    review = check_of(client, teacher)
    check = review["check"]
    assert (check["place"], check["place_from"], check["phone_lat"]) == ("not_met", "phone", 18.60)
    assert review["flags"][0].startswith("The phone was 8.9 km from Limb when the proof was sent")
    assert "No location in the photo; the phone's location is used" in review["flags"]
    assert check["look"] == "fine", "the photo may have been sent later from home: a note, not a red flag"


def test_phone_far_from_the_photo_is_noted(client: TestClient, settings: Settings) -> None:
    add_site(settings)
    teacher, student = student_in_class(client, settings)
    assert (
        send_with_phone(client, student, photo(1), lat=18.60, lng=73.858333, accuracy_m=10).status_code == 200
    )
    review = check_of(client, teacher)
    assert review["check"]["place_from"] == "photo" and review["check"]["place"] == "met"
    assert review["check"]["phone_gap_m"] > 8000
    assert any(f.startswith("The phone was 8.9 km from where the photo was taken") for f in review["flags"])


def test_no_site_for_the_mission_and_half_a_location(client: TestClient, settings: Settings) -> None:
    teacher, student = student_in_class(client, settings)
    half = send_with_phone(client, student, photo(1), lat=18.5)
    assert half.json()["error"]["code"] == "location_incomplete"
    assert send_photo(client, student, photo(1)).status_code == 200
    check = check_of(client, teacher)["check"]
    assert (check["place"], check["place_from"], check["site_village"]) == ("not_sure", "photo", None)


# ---------------------------------------------------------------- whose photo


def test_same_photo_after_a_redo_is_named(client: TestClient, settings: Settings) -> None:
    teacher, student = student_in_class(client, settings)
    assert send_photo(client, student, photo(5)).status_code == 200
    task_id = check_of(client, teacher)["task_id"]
    redo = {"decision": "redo", "note": "Show the tank lid"}
    assert (
        client.post(f"/teacher/missions/{task_id}/decide", json=redo, headers=bearer(teacher)).status_code
        == 200
    )
    assert send_photo(client, student, photo(5)).status_code == 200
    review = check_of(client, teacher)
    assert review["check"]["reused_from"] == "own_redo"
    assert review["flags"][0] == "This is the same photo that was already sent back for a new one"


def test_own_photo_for_another_mission_is_named(client: TestClient, settings: Settings) -> None:
    teacher, student = student_in_class(client, settings)
    assert send_photo(client, student, photo(6)).status_code == 200
    assert send_photo(client, student, photo(6), mission="streetlight_audit").status_code == 200
    reviews = {r["mission_id"]: r for r in to_sign(client, teacher)}
    assert reviews[MISSION]["check"]["reused"] is False
    assert reviews["streetlight_audit"]["check"]["reused_from"] == "own_other_mission"


def test_photos_stored_before_the_band_index_get_bands(settings: Settings) -> None:
    async def run() -> tuple[int, int, list[str]]:
        client = AsyncMongoClient[dict[str, Any]](MONGO_URL)
        try:
            db = client[settings.mongo_db]
            tasks = db["mission_tasks"]
            await tasks.insert_one({"_id": "a" * 24, "photo_hash": "0123456789abcdef"})
            first = await backfill_photo_bands(db)
            second = await backfill_photo_bands(db)
            raw = await tasks.find_one({"_id": "a" * 24})
            assert raw is not None
            return first, second, raw["photo_hash_bands"]
        finally:
            await client.close()

    first, second, bands = asyncio.run(run())
    assert (first, second) == (1, 0)
    assert bands == hash_bands("0123456789abcdef")


@pytest.mark.parametrize(
    "bad", [{"lat": 91, "lng": 0}, {"lat": 0, "lng": 181}, {"lat": 0, "lng": 0, "accuracy_m": -1}]
)
def test_out_of_range_phone_location_is_refused(
    client: TestClient, settings: Settings, bad: dict[str, float]
) -> None:
    _, student = student_in_class(client, settings)
    assert send_with_phone(client, student, photo(1), **bad).status_code == 422

"""Near me (PLAN_NEXT 4.3 and 4.9) over real HTTP and MongoDB: centre from the device or the district,
institutes that fit first, mentors and openings near the student, counts, place details, and speed."""

import asyncio
import time
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient

from kaabil.core.config import Settings
from kaabil.main import create_app
from kaabil.models import CareerPlan, EmployerJob, Mission
from kaabil.repositories.mongo import connect, ensure_indexes, new_id, to_mongo
from kaabil.repositories.place_repository import PlaceRepository
from kaabil.services.mentor_seed import seed_mentor_network
from kaabil.shared.domain import CareerCard, CareerRouteCard, Fact
from kaabil.shared.geo import GeoPoint
from scripts.seed_mentors import read_network
from scripts.seed_missions import read_missions
from scripts.seed_places import read_districts, read_mission_sites, read_places
from tests.agent_fakes import FakeApi
from tests.conftest import MONGO_URL
from tests.test_chat_api import bearer
from tests.test_chat_api import settings as settings
from tests.test_teacher_api import api as api

STUDENT = "+919800000021"
KARAD = (17.2870, 74.1830)  # Government ITI Karad


@pytest.fixture
def client(settings: Settings, api: FakeApi) -> Iterator[TestClient]:
    async def seed() -> None:
        mongo = connect(settings.mongo_url)
        try:
            db = mongo[settings.mongo_db]
            await ensure_indexes(db)
            repo = PlaceRepository(db)
            await repo.replace_institutes(read_places())
            await repo.replace_districts(read_districts())
            await repo.replace_mission_sites(read_mission_sites())
            catalogue = read_missions()
            for entry in catalogue.missions:
                await db["missions"].insert_one(
                    to_mongo(
                        Mission.model_validate(
                            {"_id": entry.id, "entry": entry, "catalogue_version": catalogue.version}
                        )
                    )
                )
            await seed_mentor_network(db, read_network(), settings.phone_salt)
        finally:
            await mongo.close()

    asyncio.run(seed())
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def token(client: TestClient, phone: str = STUDENT) -> str:
    response = client.post("/auth/verify", json={"phone": phone, "code": "1234", "lang": "en"})
    assert response.status_code == 200
    value: str = response.json()["access_token"]
    return value


def get(client: TestClient, tok: str, path: str, **params: Any) -> Any:
    response = client.get(path, headers=bearer(tok), params=params)
    assert response.status_code == 200, response.text
    return response.json()


def give_student(settings: Settings, tok_user_id: str, district: str, careers: list[str]) -> None:
    """A saved profile in `district` and a plan with `careers`, written straight to the database."""
    route = CareerRouteCard(
        id="r",
        label="x",
        where="district",
        duration="1 year",
        cost_min=0,
        cost_max=1,
        steps=["x"],
        status="now",
    )
    cards = [
        CareerCard(
            career_id=c,
            title=c,
            sector="x",
            stem=True,
            work_type=["private"],
            summary="x",
            fit="good",
            route=route,
            earn_after="x",
            pay_start="x",
            pay_basis="estimate",
        )
        for c in careers
    ]
    with MongoClient[dict[str, Any]](MONGO_URL) as mongo:
        db = mongo[settings.mongo_db]
        db["profiles"].insert_one(
            {
                "_id": new_id(),
                "student_id": tok_user_id,
                "status": "waiting_teacher",
                "facts": [Fact(key="district", value=district, confirmed=True).model_dump(mode="python")],
            }
        )
        plan = CareerPlan(
            id=new_id(),
            student_id=tok_user_id,
            thread_id=new_id(),
            message_id="message-0001",
            lang="en",
            cards=cards,
            summary="x",
            catalogue_version=1,
        )
        db["career_plans"].insert_one(to_mongo(plan))


def test_district_centre_without_location_and_fitting_institutes_first(
    client: TestClient, settings: Settings
) -> None:
    tok = token(client)
    me = get(client, tok, "/me")
    give_student(settings, me["id"], "satara", ["iti_electrician"])
    out = get(client, tok, "/map", radius_km=60)
    assert out["centre"]["source"] == "district" and out["centre"]["district"] == "Satara"
    institutes = [i for i in out["items"] if i["kind"] == "institute"]
    assert institutes and institutes[0]["fits"]
    fitting = [i for i in institutes if i["fits"]]
    assert {i["id"] for i in fitting} >= {"govt_iti_satara", "govt_iti_karad"}
    assert all(not i["fits"] for i in institutes[len(fitting) :])  # fitting ones come first
    assert out["counts"]["institutes_fit"] == len(fitting)
    mentors = [i for i in out["items"] if i["kind"] == "mentor"]
    assert mentors[0]["title"] == "Ravi Patil" and mentors[0]["fits"]
    openings = {i["id"] for i in out["items"] if i["kind"] == "opening"}
    assert "gvt_electrician_apprentice" in openings and out["counts"]["internships"] >= 1
    assert all(i["kind"] != "institute" or i["distance_km"] <= 60 for i in out["items"])


def test_device_location_recentres_and_sorts_by_distance(client: TestClient) -> None:
    tok = token(client)
    out = get(client, tok, "/map", lat=KARAD[0], lon=KARAD[1], radius_km=15)
    assert out["centre"]["source"] == "location" and out["centre"]["label"] == "Near you"
    distances = [i["distance_km"] for i in out["items"] if i["kind"] == "institute"]
    assert distances == sorted(distances) and distances[0] < 1  # Govt ITI Karad is right there
    assert all(d <= 15 for d in distances)
    assert not any(i["id"] == "govt_iti_satara" for i in out["items"])  # ~45 km away


def test_no_district_and_no_location_uses_a_default(client: TestClient) -> None:
    out = get(client, token(client), "/map")
    assert out["centre"]["source"] == "default"


def test_place_details_and_directions(client: TestClient, settings: Settings) -> None:
    tok = token(client)
    give_student(settings, get(client, tok, "/me")["id"], "Satara", ["iti_electrician"])
    place = get(client, tok, "/places/govt_iti_satara")
    assert place["kind"] == "iti" and "Electrician" in place["courses"]
    assert place["careers"][0]["career_id"] == "iti_electrician" and place["careers"][0]["in_my_plan"]
    assert place["directions_url"].startswith("https://www.google.com/maps/dir/?api=1&destination=17.69")
    assert place["approximate"] and "DGT" in place["source"]
    assert client.get("/places/no_such_place", headers=bearer(tok)).status_code == 404


def test_map_is_light_and_fast_and_uses_the_geo_index(client: TestClient, settings: Settings) -> None:
    tok = token(client)
    get(client, tok, "/map", lat=18.52, lon=73.86, radius_km=150)  # warm up
    start = time.perf_counter()
    out = get(client, tok, "/map", lat=18.52, lon=73.86, radius_km=150)
    elapsed = time.perf_counter() - start
    assert len(out["items"]) <= 150 and elapsed < 2.0  # generous for CI; typically well under 0.3 s
    item_keys = set(out["items"][0])
    assert item_keys <= {
        "id",
        "kind",
        "sub_kind",
        "lat",
        "lon",
        "title",
        "subtitle",
        "distance_km",
        "fits",
        "approximate",
        "radius_m",
    }
    with MongoClient[dict[str, Any]](MONGO_URL) as mongo:
        indexes = mongo[settings.mongo_db]["places"].index_information()
        assert any(spec["key"] == [("point", "2dsphere")] for spec in indexes.values())


def test_job_counts_and_roles(client: TestClient) -> None:
    tok = token(client)
    counts = get(client, tok, "/jobs/counts", lat=18.52, lon=73.86, radius_km=30)
    assert counts["jobs"] >= 2 and "government" in counts["note"]
    assert client.get("/map").status_code == 401


def test_plan_cards_get_near_you_facts_from_code(client: TestClient, settings: Settings) -> None:
    tok = token(client)
    give_student(settings, get(client, tok, "/me")["id"], "Satara", ["iti_electrician", "nurse", "lawyer"])
    nearby = {n["career_id"]: n for n in get(client, tok, "/careers/me")["nearby"]}
    assert nearby["iti_electrician"]["nearest_institute"] == "Government ITI Satara"
    assert nearby["iti_electrician"]["institutes"] >= 2 and nearby["iti_electrician"]["mentors"] >= 1
    assert nearby["iti_electrician"]["openings"] >= 1
    assert nearby["nurse"]["nearest_institute"] == "Krishna Institute of Nursing Sciences, Karad"
    assert nearby["lawyer"]["institutes"] == 0 and nearby["lawyer"]["nearest_institute"] is None


def add_job(settings: Settings, village: str, lat: float, lon: float, status: str = "published") -> str:
    job = EmployerJob.model_validate(
        {
            "_id": new_id(),
            "owner_id": new_id(),
            "message_sid": "test:" + new_id(),
            "provider": "vonage",
            "lang": "hi",
            "status": status,
            "details": {
                "shop": "Gupta Kirana",
                "role": "Shop helper",
                "village": village,
                "days": "Mon-Sat",
                "hours": "4-8 pm",
                "openings": 1,
                "pay": 6000,
                "period": "month",
            },
            "point": GeoPoint.at(lat, lon),
            "radius_m": 150,
        }
    )
    with MongoClient[dict[str, Any]](MONGO_URL) as mongo:
        mongo[settings.mongo_db]["employer_jobs"].insert_one(to_mongo(job))
    return job.id


def test_gaon_ke_kaam_are_vacancies_with_a_place(client: TestClient, settings: Settings) -> None:
    near = add_job(settings, "Limb", 17.7305, 73.9705)
    closed = add_job(settings, "Degaon", 17.7120, 74.0450, status="closed")
    far = add_job(settings, "Ozar", 20.09, 73.93)
    tok = token(client)
    out = get(client, tok, "/map", lat=17.68, lon=74.02, radius_km=20, lang="hi")
    missions = [i for i in out["items"] if i["kind"] == "mission"]
    assert [m["id"] for m in missions] == [near] and out["counts"]["missions"] == 1
    [pin] = missions
    assert (pin["sub_kind"], pin["title"], pin["radius_m"], pin["fits"]) == ("job", "Shop helper", 150, True)
    assert pin["subtitle"] == "Limb · Gupta Kirana · ₹6,000 प्रति माह", "pay words in the asked language"
    assert closed not in {i["id"] for i in out["items"]}
    assert far in {i["id"] for i in get(client, tok, "/map", lat=20.09, lon=73.93, radius_km=20)["items"]}

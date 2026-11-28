"""Village Missions as employer jobs: interest with the student's details for the employer, accept or
decline (numbers only after accept), a proof photo through the Proof Checker, and the employer's
confirmation, which puts a Proof of Skill on the Kaabil Card."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient
from pymongo import MongoClient

from kaabil.core.config import Settings
from kaabil.integrations.agents.others import PhotoCheckOut
from kaabil.models import EmployerJob
from kaabil.repositories.mongo import new_id, to_mongo
from tests.conftest import MONGO_URL
from tests.test_chat_api import bearer, login
from tests.test_chat_api import settings as settings
from tests.test_missions_api import FakeVision, photo
from tests.test_missions_api import api as api
from tests.test_missions_api import client as client
from tests.test_teacher_api import save_profile

EMPLOYER = "+919800000040"
OTHER_EMPLOYER = "+919800000041"
STUDENT = "+919800000001"
OTHER_STUDENT = "+919800000002"


def employer(client: TestClient, settings: Settings, phone: str = EMPLOYER) -> tuple[str, dict[str, str]]:
    body = login(client, phone)
    with MongoClient[dict[str, Any]](MONGO_URL) as mongo:
        mongo[settings.mongo_db]["users"].update_one(
            {"_id": body["user"]["id"]},
            {"$set": {"role": "partner", "partner_type": "employer", "name": "Gupta Kirana"}},
        )
    return body["user"]["id"], bearer(login(client, phone)["access_token"])


def post_job(settings: Settings, owner_id: str, status: str = "published") -> str:
    job = EmployerJob.model_validate(
        {
            "_id": new_id(),
            "owner_id": owner_id,
            "message_sid": "vonage:" + new_id(),
            "provider": "vonage",
            "lang": "hi",
            "status": status,
            "details": {
                "shop": "Gupta Kirana",
                "role": "Shop helper",
                "village": "Rampur",
                "days": "Mon-Sat",
                "hours": "4-8 pm",
                "openings": 1,
                "pay": 6000,
                "period": "month",
            },
        }
    )
    with MongoClient[dict[str, Any]](MONGO_URL) as mongo:
        mongo[settings.mongo_db]["employer_jobs"].insert_one(to_mongo(job))
    return job.id


def student(client: TestClient, phone: str = STUDENT, with_profile: bool = True) -> dict[str, str]:
    token = login(client, phone)["access_token"]
    if with_profile:
        save_profile(client, token)
    return bearer(token)


def send_proof(client: TestClient, auth: dict[str, str], job_id: str, data: bytes) -> Any:
    return client.post(
        f"/jobs/{job_id}/proof", files={"photo": ("work.jpg", data, "image/jpeg")}, headers=auth
    )


def db_rows(settings: Settings, collection: str, query: dict[str, Any]) -> list[dict[str, Any]]:
    with MongoClient[dict[str, Any]](MONGO_URL) as mongo:
        return list(mongo[settings.mongo_db][collection].find(query))


def test_interest_accept_proof_confirm_gives_a_proof_of_skill(client: TestClient, settings: Settings) -> None:
    client.app.state.vision = FakeVision(  # type: ignore[attr-defined]
        PhotoCheckOut(shows_task="met", what_it_shows="A tidy shop counter", faces_present=False)
    )
    owner_id, owner = employer(client, settings)
    job_id = post_job(settings, owner_id)
    me = student(client)

    [job] = client.get("/jobs", headers=me).json()
    assert (job["id"], job["hire_status"], job["employer_phone"]) == (job_id, None, None)
    assert send_proof(client, me, job_id, photo(1)).json()["error"]["code"] == "hire_not_found"
    for _ in range(2):
        assert client.post(f"/jobs/{job_id}/interest", headers=me).status_code == 204

    [hire] = client.get("/employer/hires", headers=owner).json()
    assert hire["status"] == "interested" and hire["role"] == "Shop helper"
    assert hire["first_name"] and hire["phone"] is None, "no number before the employer accepts"
    told = db_rows(settings, "notifications", {"user_id": owner_id, "kind": "job"})
    assert [(n["channel"], n["text_key"], n["status"]) for n in told] == [
        ("whatsapp", "job.interest", "queued")
    ]
    assert told[0]["values"]["role"] == "Shop helper"

    assert send_proof(client, me, job_id, photo(1)).json()["error"]["code"] == "not_accepted"
    accepted = client.post(f"/employer/hires/{hire['id']}/decide", json={"decision": "accept"}, headers=owner)
    assert accepted.status_code == 200 and accepted.json()["phone"] == STUDENT
    again = client.post(f"/employer/hires/{hire['id']}/decide", json={"decision": "accept"}, headers=owner)
    assert again.status_code == 200, "the same answer again is a safe retry"
    [job] = client.get("/jobs", headers=me).json()
    assert (job["hire_status"], job["employer_name"], job["employer_phone"]) == (
        "accepted",
        "Gupta Kirana",
        EMPLOYER,
    )

    assert send_proof(client, me, job_id, photo(1)).status_code == 200
    assert send_proof(client, me, job_id, photo(1)).json()["status"] == "proof_sent", "a retry"
    assert send_proof(client, me, job_id, photo(2)).json()["error"]["code"] == "waiting_for_employer"
    [hire] = client.get(f"/employer/hires?job_id={job_id}", headers=owner).json()
    assert hire["status"] == "proof_sent" and hire["check"]["shows_task"] == "met"
    assert hire["check"]["place"] == "not_sure", "a vacancy has no point yet"
    assert hire["check"]["summary"] == "Looks fine"
    proof_note = db_rows(settings, "notifications", {"user_id": owner_id, "text_key": "job.proof"})
    assert proof_note[0]["values"]["summary"] == "Looks fine"
    assert client.get(f"/hires/{hire['id']}/photo", headers=owner).status_code == 200
    assert client.get(f"/hires/{hire['id']}/photo", headers=me).status_code == 200
    other = student(client, OTHER_STUDENT, with_profile=False)
    assert client.get(f"/hires/{hire['id']}/photo", headers=other).status_code == 404
    _, stranger = employer(client, settings, OTHER_EMPLOYER)
    assert client.get(f"/hires/{hire['id']}/photo", headers=stranger).status_code == 404
    confirm_url = f"/employer/hires/{hire['id']}/confirm"
    assert client.post(confirm_url, json={"decision": "confirm"}, headers=stranger).status_code == 404

    assert client.post(confirm_url, json={"decision": "redo"}, headers=owner).status_code == 422
    redo = {"decision": "redo", "note": "Show the shelves you arranged"}
    assert client.post(confirm_url, json=redo, headers=owner).json()["status"] == "redo"
    [job] = client.get("/jobs", headers=me).json()
    assert (job["hire_status"], job["employer_note"]) == ("redo", "Show the shelves you arranged")
    assert send_proof(client, me, job_id, photo(1)).status_code == 200
    [hire] = client.get("/employer/hires", headers=owner).json()
    assert hire["check"]["reused_from"] == "own_redo"
    assert hire["flags"][0] == "This is the same photo that was already sent back for a new one"

    done = client.post(confirm_url, json={"decision": "confirm"}, headers=owner).json()
    assert done["status"] == "confirmed"
    proofs = client.get("/profile/me", headers=me).json()["proofs"]
    assert [(p["mission_id"], p["title"], p["confirmed_by"]) for p in proofs] == [
        (f"job_{job_id}", "Shop helper", "Gupta Kirana")
    ]
    student_notes = {n["text_key"] for n in client.get("/notifications", headers=me).json()["items"]}
    assert {"job.accepted", "job.redo", "job.confirmed"} <= student_notes


def test_decline_keeps_numbers_private_and_only_employers_answer(
    client: TestClient, settings: Settings
) -> None:
    owner_id, owner = employer(client, settings)
    job_id = post_job(settings, owner_id)
    me = student(client, with_profile=False)
    assert client.post(f"/jobs/{job_id}/interest", headers=me).status_code == 204
    [hire] = client.get("/employer/hires", headers=owner).json()

    not_employer = student(client, OTHER_STUDENT, with_profile=False)
    assert client.get("/employer/hires", headers=not_employer).status_code == 403
    declined = client.post(
        f"/employer/hires/{hire['id']}/decide", json={"decision": "decline"}, headers=owner
    )
    assert declined.json()["status"] == "declined" and declined.json()["phone"] is None
    change = client.post(f"/employer/hires/{hire['id']}/decide", json={"decision": "accept"}, headers=owner)
    assert change.json()["error"]["code"] == "already_answered"
    [job] = client.get("/jobs", headers=me).json()
    assert (job["hire_status"], job["employer_phone"]) == ("declined", None)

    closed = post_job(settings, owner_id, status="closed")
    assert client.post(f"/jobs/{closed}/interest", headers=me).json()["error"]["code"] == "job_unavailable"
    assert closed not in {j["id"] for j in client.get("/jobs", headers=me).json()}


def test_an_accepted_student_still_sees_a_closed_job(client: TestClient, settings: Settings) -> None:
    owner_id, owner = employer(client, settings)
    job_id = post_job(settings, owner_id)
    me = student(client, with_profile=False)
    client.post(f"/jobs/{job_id}/interest", headers=me)
    [hire] = client.get("/employer/hires", headers=owner).json()
    client.post(f"/employer/hires/{hire['id']}/decide", json={"decision": "accept"}, headers=owner)
    assert client.post(f"/employer/jobs/{job_id}/close", headers=owner).status_code == 204
    [job] = client.get("/jobs", headers=me).json()
    assert job["hire_status"] == "accepted", "so they can still send the photo of their work"


def test_a_vacancy_with_a_place_checks_where_the_photo_was_taken(
    client: TestClient, settings: Settings
) -> None:
    client.app.state.vision = FakeVision(  # type: ignore[attr-defined]
        PhotoCheckOut(shows_task="met", what_it_shows="A shop counter", faces_present=False)
    )
    owner_id, owner = employer(client, settings)
    job_id = post_job(settings, owner_id)
    with MongoClient[dict[str, Any]](MONGO_URL) as mongo:
        mongo[settings.mongo_db]["employer_jobs"].update_one(
            {"_id": job_id},
            {"$set": {"point": {"type": "Point", "coordinates": [73.9705, 17.7305]}, "radius_m": 150}},
        )
    me = student(client, with_profile=False)
    client.post(f"/jobs/{job_id}/interest", headers=me)
    [hire] = client.get("/employer/hires", headers=owner).json()
    client.post(f"/employer/hires/{hire['id']}/decide", json={"decision": "accept"}, headers=owner)

    spot = {"lat": "17.7306", "lng": "73.9706", "accuracy_m": "10"}  # about 15 m away
    sent = client.post(
        f"/jobs/{job_id}/proof",
        files={"photo": ("w.jpg", photo(3, gps=False), "image/jpeg")},
        data=spot,
        headers=me,
    )
    assert sent.status_code == 200, sent.text
    [hire] = client.get("/employer/hires", headers=owner).json()
    check = hire["check"]
    assert (check["place"], check["place_from"], check["site_village"], check["site_radius_m"]) == (
        "met",
        "phone",
        "Rampur",
        150,
    )
    assert check["site_distance_m"] < 30

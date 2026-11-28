"""The mentor view (2026-11-28): mentors sell modules (simulated payment, split recorded once), see every
job they can refer to (organisations' openings and employers' WhatsApp vacancies) and refer their mentees."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient
from pymongo import MongoClient

from kaabil.core.config import Settings
from kaabil.shared.common import utcnow
from tests.conftest import MONGO_URL
from tests.mentor_helpers import OTHER_MENTOR, join_group, make_mentor
from tests.test_chat_api import bearer, login
from tests.test_chat_api import settings as settings
from tests.test_teacher_api import STUDENT
from tests.test_teacher_api import api as api
from tests.test_teacher_api import client as client

OTHER_STUDENT = "+919800000002"
EMPLOYER_JOB = "665f1c2ab3e4d5f6a7b8c9f0"

MODULE = {
    "title": "Numbers fast",
    "about": "Shortcuts for bank exams",
    "career_ids": ["bank_clerk"],
    "lang": "en",
    "price": 49,
    "lessons": [
        {"title": "Percentages", "body": "10% is one place left."},
        {"title": "Ratios", "body": "Parts of one whole.", "link": "https://example.org/ratios"},
    ],
}


def notices(client: TestClient, token: str, kind: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = client.get("/notifications", headers=bearer(token)).json()["items"]
    return [n for n in items if n["kind"] == kind]


def test_a_mentor_sells_a_module_and_a_student_buys_it_once(client: TestClient, settings: Settings) -> None:
    mentor, _ = make_mentor(client, settings)
    student = login(client, STUDENT)["access_token"]
    assert client.post("/mentor/modules", json=MODULE, headers=bearer(student)).status_code == 403

    made = client.post("/mentor/modules", json=MODULE, headers=bearer(mentor))
    assert made.status_code == 201, made.text
    module_id = made.json()["id"]
    too_dear = client.post("/mentor/modules", json=MODULE | {"price": 9000}, headers=bearer(mentor))
    assert too_dear.status_code == 422
    free = client.post(
        "/mentor/modules",
        json=MODULE | {"title": "Bank exam: first 30 days", "price": 0},
        headers=bearer(mentor),
    ).json()

    [*_, listed] = client.get("/modules", headers=bearer(student)).json()
    shop = {m["id"]: m for m in client.get("/modules", headers=bearer(student)).json()}
    assert listed["id"] in shop
    paid = shop[module_id]
    assert (paid["owned"], paid["price"], paid["mentor"]["name"]) == (False, 49, "Meena")
    assert [lesson["body"] for lesson in paid["lessons"]] == [None, None], "locked until bought"
    assert shop[free["id"]]["owned"] is True and shop[free["id"]]["lessons"][0]["body"]

    bought = client.post(f"/modules/{module_id}/buy", headers=bearer(student))
    assert bought.status_code == 200, bought.text
    assert bought.json()["status"] == "simulated" and bought.json()["module"]["owned"] is True
    assert bought.json()["module"]["lessons"][1]["link"] == "https://example.org/ratios"
    again = client.post(f"/modules/{module_id}/buy", headers=bearer(student)).json()
    assert again["note"] == "You already have this module."

    mine = client.get("/mentor/modules", headers=bearer(mentor)).json()
    assert (mine["earned"], len(mine["sales"]), mine["kaabil_share_percent"]) == (40, 1, 20)
    assert {m["id"]: m["sales"] for m in mine["modules"]}[module_id] == 1
    with MongoClient[dict[str, Any]](MONGO_URL) as mongo:
        [sale] = list(mongo[settings.mongo_db]["module_purchases"].find({"module_id": module_id}))
    assert (sale["price"], sale["mentor_rupees"], sale["kaabil_rupees"]) == (49, 40, 9)
    [told] = notices(client, mentor, "module_sale")
    assert told["text"].endswith("bought your module Numbers fast. You earn ₹40.")

    other_mentor, _ = make_mentor(client, settings, OTHER_MENTOR, "Ravi")
    stolen = client.patch(f"/mentor/modules/{module_id}", json={"price": 1}, headers=bearer(other_mentor))
    assert stolen.status_code == 404
    off = client.patch(f"/mentor/modules/{module_id}", json={"active": False}, headers=bearer(mentor))
    assert off.json()["active"] is False
    newcomer = login(client, OTHER_STUDENT)["access_token"]
    assert module_id not in {m["id"] for m in client.get("/modules", headers=bearer(newcomer)).json()}
    assert client.post(f"/modules/{module_id}/buy", headers=bearer(newcomer)).status_code == 409
    kept = client.get(f"/modules/{module_id}", headers=bearer(student)).json()
    assert kept["owned"] is True and kept["lessons"][0]["body"], "a buyer keeps it when it is taken off sale"


def seed_jobs(settings: Settings) -> None:
    now = utcnow()
    with MongoClient[dict[str, Any]](MONGO_URL) as mongo:
        db = mongo[settings.mongo_db]
        db["openings"].insert_one(
            {
                "_id": "trust_bank_mitra",
                "organisation_id": "test_trust",
                "title": "Bank Mitra trainee",
                "kind": "internship",
                "about": "Six months at a village bank point",
                "district": "Satara",
                "state": "Maharashtra",
                "career_ids": ["bank_clerk"],
                "skills": ["accounts"],
                "updated_at": now,
            }
        )
        db["employer_jobs"].insert_one(
            {
                "_id": EMPLOYER_JOB,
                "owner_id": "665f1c2ab3e4d5f6a7b8c9aa",
                "message_sid": "SM-test-1",
                "provider": "twilio",
                "lang": "hi",
                "status": "published",
                "details": {
                    "shop": "Patil Kirana",
                    "role": "Shop helper",
                    "village": "Limb",
                    "days": "Mon to Sat",
                    "hours": "9 to 5",
                    "openings": 2,
                    "pay": 400,
                    "period": "day",
                },
                "created_at": now,
                "updated_at": now,
            }
        )


def test_a_mentor_sees_both_kinds_of_job_and_refers_only_mentees(
    client: TestClient, settings: Settings
) -> None:
    mentor, cohort_id = make_mentor(client, settings)
    seed_jobs(settings)
    body = login(client, STUDENT)
    student, student_id = body["access_token"], body["user"]["id"]
    stranger_id = login(client, OTHER_STUDENT)["user"]["id"]
    join_group(client, student, cohort_id)

    jobs = client.get("/mentor/jobs", headers=bearer(mentor))
    assert jobs.status_code == 200, jobs.text
    by_id = {j["id"]: j for j in jobs.json()}
    opening, local = by_id["trust_bank_mitra"], by_id[EMPLOYER_JOB]
    assert (opening["source"], opening["fits_your_paths"], opening["near_you"]) == ("opening", True, True)
    assert jobs.json()[0]["id"] == "trust_bank_mitra", "the mentor's paths and district first"
    assert (local["source"], local["title"], local["employer"], local["pay"]) == (
        "employer_job",
        "Shop helper",
        "Patil Kirana",
        "₹400 a day",
    )
    assert client.get("/mentor/jobs", headers=bearer(student)).status_code == 403
    assert [m["id"] for m in client.get("/mentor/mentees", headers=bearer(mentor)).json()] == [student_id]

    sent = client.post(
        "/referrals",
        json={"student_id": student_id, "employer_job_id": EMPLOYER_JOB, "note": "Go on Monday"},
        headers=bearer(mentor),
    )
    assert sent.status_code == 200, sent.text
    assert sent.json()["job"]["title"] == "Shop helper" and sent.json()["opening"] is None
    same = client.post(
        "/referrals", json={"student_id": student_id, "employer_job_id": EMPLOYER_JOB}, headers=bearer(mentor)
    )
    assert same.json()["id"] == sent.json()["id"], "referring again returns the first referral"
    to_opening = client.post(
        "/referrals",
        json={"student_id": student_id, "opening_id": "trust_bank_mitra"},
        headers=bearer(mentor),
    )
    assert to_opening.json()["job"]["source"] == "opening"

    not_mine = client.post(
        "/referrals",
        json={"student_id": stranger_id, "opening_id": "trust_bank_mitra"},
        headers=bearer(mentor),
    )
    assert not_mine.status_code == 403 and not_mine.json()["error"]["code"] == "not_your_mentee"
    both = client.post(
        "/referrals",
        json={"student_id": student_id, "opening_id": "trust_bank_mitra", "employer_job_id": EMPLOYER_JOB},
        headers=bearer(mentor),
    )
    assert both.status_code == 422
    missing = client.post(
        "/referrals",
        json={"student_id": student_id, "employer_job_id": "665f1c2ab3e4d5f6a7b8c9ff"},
        headers=bearer(mentor),
    )
    assert missing.status_code == 404

    referred = {j["id"]: j["referred"] for j in client.get("/mentor/jobs", headers=bearer(mentor)).json()}
    assert referred[EMPLOYER_JOB] == [student_id] and referred["trust_bank_mitra"] == [student_id]
    got = client.get("/referrals", headers=bearer(student)).json()
    assert {r["job"]["title"] for r in got} == {"Shop helper", "Bank Mitra trainee"}
    [row] = client.get("/mentor/mentees", headers=bearer(mentor)).json()
    assert (row["id"], row["via"], row["cohorts"], row["phone"]) == (
        student_id,
        "group",
        ["Meena's group"],
        STUDENT,
    )
    assert (row["has_card"], row["proofs"], row["to_sign"], row["referrals"], row["vouched"]) == (
        False,
        0,
        0,
        2,
        0,
    )
    assert row["joined_at"] is not None
    other_mentor, _ = make_mentor(client, settings, OTHER_MENTOR, "Ravi")
    assert client.get("/mentor/mentees", headers=bearer(other_mentor)).json() == [], "only their own students"
    told = notices(client, student, "referral")
    assert {n["text"] for n in told} == {
        "Your mentor referred you for Shop helper.",
        "Your mentor referred you for Bank Mitra trainee.",
    }

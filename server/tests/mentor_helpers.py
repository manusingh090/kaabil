"""Test helpers: a mentor with a mentor profile and an open group, and a student who joined it.

Since 2026-11-28 the student's mentor (not a class teacher) signs Village Missions and gets the alerts."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient
from pymongo import MongoClient

from kaabil.core.config import Settings
from tests.conftest import MONGO_URL
from tests.test_chat_api import bearer, login

MENTOR = "+919800000901"
OTHER_MENTOR = "+919800000902"
ORG = "test_trust"


def make_mentor(
    client: TestClient, settings: Settings, phone: str = MENTOR, name: str = "Meena"
) -> tuple[str, str]:
    """Log the phone in, make it a mentor (as seed_mentors does) with one open group.
    Returns (mentor token, cohort id)."""
    body = login(client, phone)
    user_id = body["user"]["id"]
    with MongoClient[dict[str, Any]](MONGO_URL) as mongo:
        db = mongo[settings.mongo_db]
        db["users"].update_one({"_id": user_id}, {"$set": {"role": "mentor", "name": name}})
        db["organisations"].update_one(
            {"_id": ORG},
            {"$set": {"name": "Test Trust", "kind": "ngo", "verified": True, "about": ""}},
            upsert=True,
        )
        db["mentors"].update_one(
            {"_id": user_id},
            {
                "$set": {
                    "organisation_id": ORG,
                    "title": "Bank officer",
                    "career_ids": ["bank_clerk"],
                    "languages": ["hi", "en"],
                    "help_offered": "",
                    "district": "Satara",
                    "active": True,
                }
            },
            upsert=True,
        )
    token: str = body["access_token"]
    made = client.post(
        "/cohorts", json={"name": f"{name}'s group", "district": "Satara"}, headers=bearer(token)
    )
    assert made.status_code == 200, made.text
    cohort_id: str = made.json()["id"]
    return token, cohort_id


def join_group(client: TestClient, student: str, cohort_id: str) -> None:
    joined = client.post(f"/cohorts/{cohort_id}/join", headers=bearer(student))
    assert joined.status_code == 200, joined.text


def student_with_mentor(
    client: TestClient, settings: Settings, phone: str, mentor_phone: str = MENTOR
) -> tuple[str, str]:
    """A mentor with an open group and a student who joined it: (mentor token, student token)."""
    mentor, cohort_id = make_mentor(client, settings, mentor_phone)
    student = login(client, phone)["access_token"]
    join_group(client, student, cohort_id)
    return mentor, student

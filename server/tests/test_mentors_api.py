"""Mentors and cohorts (PLAN_NEXT 4.4) over real HTTP and MongoDB: finding a cohort, joining, group and
one-to-one chats translated for each reader, voice notes, endorsements on the card and referrals.

Demo build, open by design: phone numbers are part of the responses on purpose."""

import asyncio
from collections.abc import Iterator
from dataclasses import replace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from kaabil.core.config import Settings
from kaabil.integrations.sarvam import Transcript
from kaabil.integrations.storage import generate_key
from kaabil.main import create_app
from kaabil.repositories.mongo import connect, ensure_indexes
from kaabil.services.mentor_seed import seed_mentor_network
from kaabil.services.voice_service import VoiceService
from kaabil.shared.common import Lang
from scripts.seed_mentors import read_network
from tests.agent_fakes import FakeApi
from tests.test_chat_api import bearer, login
from tests.test_chat_api import settings as settings
from tests.test_teacher_api import api as api
from tests.wav import silent_wav

RAVI = "+919800020001"  # mentor, Marathi first, open cohort (electrician paths), Satara
MEENA = "+919800020004"  # mentor, closed cohort (bank and state exams)
POOJA = "+919800030001"  # demo student already in Ravi's cohort
NEW_STUDENT = "+919800000011"


class FakeSpeech:
    """Translation marks the target language, so tests can see who got which text."""

    async def speech_to_text(self, audio: bytes, filename: str, lang: Lang) -> Transcript:
        return Transcript("मला वायरिंग शिकायचे आहे", "mr-IN", None)

    async def translate(self, text: str, source: Lang, target: Lang, *, words: bool = False) -> str:
        return f"[{target}] {text}"

    async def text_to_speech(self, text: str, lang: Lang, pace: float = 1.0) -> bytes:
        return silent_wav(0.1)

    async def aclose(self) -> None:
        pass


@pytest.fixture
def client(settings: Settings, api: FakeApi) -> Iterator[TestClient]:
    settings = replace(settings, file_encryption_key=generate_key())

    async def seed() -> None:
        mongo = connect(settings.mongo_url)
        try:
            db = mongo[settings.mongo_db]
            await ensure_indexes(db)
            await seed_mentor_network(db, read_network(), settings.phone_salt)
        finally:
            await mongo.close()

    asyncio.run(seed())
    with TestClient(create_app(settings)) as test_client:
        test_client.app.state.voice = VoiceService(FakeSpeech())  # type: ignore[attr-defined]
        yield test_client


def token(client: TestClient, phone: str, lang: str = "en") -> str:
    response = client.post("/auth/verify", json={"phone": phone, "code": "1234", "lang": lang})
    assert response.status_code == 200, response.text
    value: str = response.json()["access_token"]
    return value


def get(client: TestClient, tok: str, path: str, **params: Any) -> Any:
    response = client.get(path, headers=bearer(tok), params=params)
    assert response.status_code == 200, response.text
    return response.json()


def cohort_named(client: TestClient, tok: str, name: str) -> dict[str, Any]:
    return next(c for c in get(client, tok, "/cohorts") if c["name"] == name)


def test_cohorts_are_ranked_with_reasons_and_show_phone_numbers(client: TestClient) -> None:
    student = token(client, NEW_STUDENT)
    cohorts = get(client, student, "/cohorts", career="iti_electrician", lat=17.68, lon=74.02)
    assert cohorts[0]["name"] == "Satara wiring and repair crew"
    why = " ".join(cohorts[0]["why"])
    assert "Same paths as your plan" in why and "km away" in why and "Open" in why
    assert cohorts[0]["mentor"]["phone"] == RAVI  # demo: numbers are shown so people can call
    detail = get(client, student, f"/cohorts/{cohorts[0]['id']}")
    phones = {m["person"]["phone"] for m in detail["members"]}
    assert POOJA in phones and detail["members_count"] == 2
    mentor = get(client, student, f"/mentors/{cohorts[0]['mentor']['id']}")
    assert mentor["organisation"]["name"] == "Gram Vikas Trust" and "iti_electrician" in mentor["career_ids"]
    assert len(mentor["career_titles"]) == len(mentor["career_ids"])  # ids when the catalogue is not seeded


def test_open_cohort_joins_at_once_and_closed_needs_the_mentor(client: TestClient) -> None:
    student = token(client, NEW_STUDENT)
    ravi_group = cohort_named(client, student, "Satara wiring and repair crew")
    joined = client.post(f"/cohorts/{ravi_group['id']}/join", headers=bearer(student)).json()
    assert joined["my_status"] == "member" and joined["members_count"] == 3
    again = client.post(f"/cohorts/{ravi_group['id']}/join", headers=bearer(student)).json()
    assert again["members_count"] == 3  # safe to repeat

    meena_group = cohort_named(client, student, "Sarkari naukri study group")
    asked = client.post(f"/cohorts/{meena_group['id']}/join", headers=bearer(student)).json()
    assert asked["my_status"] == "requested"
    meena = token(client, MEENA)
    notes = get(client, meena, "/notifications")["items"]
    assert any(n["kind"] == "cohort_join" for n in notes)
    me = get(client, student, "/me")
    accepted = client.post(
        f"/cohorts/{meena_group['id']}/members/{me['id']}", json={"action": "accept"}, headers=bearer(meena)
    ).json()
    assert {m["person"]["id"]: m["status"] for m in accepted["members"]}[me["id"]] == "member"
    mine = get(client, student, "/cohorts/mine")
    assert {c["name"] for c in mine} == {"Satara wiring and repair crew", "Sarkari naukri study group"}

    not_mine = client.post(
        f"/cohorts/{ravi_group['id']}/members/{me['id']}", json={"action": "remove"}, headers=bearer(meena)
    )
    assert not_mine.status_code == 403
    assert client.post("/cohorts", json={"name": "x"}, headers=bearer(student)).status_code == 403


def test_group_chat_is_translated_for_each_reader_and_polled(client: TestClient) -> None:
    student = token(client, NEW_STUDENT, lang="hi")
    group = cohort_named(client, student, "Satara wiring and repair crew")
    conversation = group["conversation_id"]
    outsider = client.post(
        f"/conversations/{conversation}/messages", data={"text": "hello"}, headers=bearer(student)
    )
    assert outsider.status_code == 403  # join first
    client.post(f"/cohorts/{group['id']}/join", headers=bearer(student))

    sent = client.post(
        f"/conversations/{conversation}/messages", data={"text": "मुझे वायरिंग सीखनी है"}, headers=bearer(student)
    )
    assert sent.status_code == 200, sent.text
    assert sent.json()["lang"] == "hi" and sent.json()["mine"]

    ravi = token(client, RAVI)  # logs in as a mentor (seeded), app language Marathi
    page = get(client, ravi, f"/conversations/{conversation}/messages", lang="mr")
    last = page["messages"][-1]
    assert last["text"] == "[mr] मुझे वायरिंग सीखनी है" and last["original"] == "मुझे वायरिंग सीखनी है"
    assert last["sender"]["role"] == "student" and not last["mine"]
    chats = get(client, ravi, "/conversations")
    assert next(c for c in chats if c["id"] == conversation)["unread"] == 0  # reading marks it read

    reply = client.post(
        f"/conversations/{conversation}/messages", data={"text": "उद्या ITI ला या"}, headers=bearer(ravi)
    )
    assert reply.status_code == 200
    newer = get(
        client, student, f"/conversations/{conversation}/messages", after=page["server_time"], lang="hi"
    )
    assert [m["text"] for m in newer["messages"]] == ["[hi] उद्या ITI ला या"]
    student_chats = get(client, student, "/conversations")
    assert any(c["id"] == conversation and c["kind"] == "group" for c in student_chats)
    alerts = [n for n in get(client, student, "/notifications")["items"] if n["kind"] == "mentor_reply"]
    assert len(alerts) == 1
    assert alerts[0]["target"] == {"screen": "conversation", "id": conversation}
    assert "Satara wiring and repair crew में संदेश भेजा" in alerts[0]["text"], "Hindi, group name as it is"
    ravi_alerts = [n for n in get(client, ravi, "/notifications")["items"] if n["kind"] == "mentor_reply"]
    assert ravi_alerts, "a student posting in the group alerts the mentor"

    classmate = token(client, "+919800000077", lang="en")
    client.post(f"/cohorts/{group['id']}/join", headers=bearer(classmate))
    client.post(f"/conversations/{conversation}/messages", data={"text": "me too"}, headers=bearer(classmate))
    again = [n for n in get(client, student, "/notifications")["items"] if n["kind"] == "mentor_reply"]
    assert len(again) == 1, "students posting to each other raise no alert"

    client.patch(
        f"/cohorts/{group['id']}",
        json={"announce_only": True, "pinned": "Exam on Monday"},
        headers=bearer(ravi),
    )
    blocked = client.post(
        f"/conversations/{conversation}/messages", data={"text": "ok"}, headers=bearer(student)
    )
    assert blocked.status_code == 403
    convo = get(client, student, f"/conversations/{conversation}/messages")["conversation"]
    assert convo["pinned"] == "Exam on Monday" and not convo["can_post"]


def test_direct_chat_voice_note_endorsement_and_referral(client: TestClient) -> None:
    student = token(client, NEW_STUDENT, lang="mr")
    me = get(client, student, "/me")
    ravi = token(client, RAVI)
    ravi_id = get(client, ravi, "/me")["id"]

    direct = client.post("/conversations/direct", json={"user_id": me["id"]}, headers=bearer(ravi)).json()
    assert direct["kind"] == "direct" and direct["other"]["phone"] == NEW_STUDENT
    same = client.post("/conversations/direct", json={"user_id": ravi_id}, headers=bearer(student)).json()
    assert same["id"] == direct["id"] and same["other"]["phone"] == RAVI

    voice = client.post(
        f"/conversations/{direct['id']}/messages",
        files={"audio": ("note.wav", silent_wav(1.0), "audio/wav")},
        headers=bearer(student),
    )
    assert voice.status_code == 200, voice.text
    assert voice.json()["has_voice"] and voice.json()["original"] == "मला वायरिंग शिकायचे आहे"
    audio = client.get(f"/conversations/{direct['id']}/audio/{voice.json()['id']}", headers=bearer(ravi))
    assert audio.status_code == 200 and audio.content.startswith(b"RIFF")
    to_ravi = [
        n for n in get(client, ravi, "/notifications", lang="en")["items"] if n["kind"] == "mentor_reply"
    ]
    assert to_ravi[0]["text"].endswith("sent you a message.")
    assert to_ravi[0]["target"] == {"screen": "conversation", "id": direct["id"]}

    endorsed = client.post(
        "/endorsements",
        json={"student_id": me["id"], "skill": "Safe wiring", "note": "Careful work"},
        headers=bearer(ravi),
    )
    assert endorsed.status_code == 200 and endorsed.json()["organisation"] == "Gram Vikas Trust"
    page = get(client, ravi, f"/mentor/students/{me['id']}")
    assert page["person"]["phone"] == NEW_STUDENT and page["endorsements"][0]["skill"] == "Safe wiring"

    openings = get(client, student, "/openings", career="iti_electrician")
    assert openings[0]["id"] == "gvt_electrician_apprentice"
    referral = client.post(
        "/referrals",
        json={"student_id": me["id"], "opening_id": openings[0]["id"], "note": "Apply now"},
        headers=bearer(ravi),
    ).json()
    mine = get(client, student, "/referrals")
    assert mine[0]["id"] == referral["id"] and mine[0]["status"] == "sent"
    applied = client.patch(
        f"/referrals/{referral['id']}", json={"status": "applied"}, headers=bearer(student)
    )
    assert applied.json()["status"] == "applied"
    assert get(client, ravi, "/referrals")[0]["status"] == "applied"


def test_student_cannot_endorse_and_direct_needs_a_mentor_and_a_student(client: TestClient) -> None:
    student = token(client, NEW_STUDENT)
    pooja = token(client, POOJA)
    pooja_id = get(client, pooja, "/me")["id"]
    assert (
        client.post(
            "/endorsements", json={"student_id": pooja_id, "skill": "x"}, headers=bearer(student)
        ).status_code
        == 403
    )
    assert (
        client.post("/conversations/direct", json={"user_id": pooja_id}, headers=bearer(student)).status_code
        == 422
    )


def test_deleting_the_profile_removes_cohort_membership_and_direct_chats(client: TestClient) -> None:
    student = token(client, NEW_STUDENT)
    me = get(client, student, "/me")
    group = cohort_named(client, student, "Satara wiring and repair crew")
    client.post(f"/cohorts/{group['id']}/join", headers=bearer(student))
    ravi = token(client, RAVI)
    client.post("/conversations/direct", json={"user_id": me["id"]}, headers=bearer(ravi))
    assert client.delete("/profile/me", headers=bearer(student)).status_code == 204
    assert get(client, student, "/cohorts/mine") == []
    assert all(c["kind"] != "direct" for c in get(client, ravi, "/conversations"))
    members = get(client, ravi, f"/cohorts/{group['id']}")["members"]
    assert me["id"] not in {m["person"]["id"] for m in members}


def test_login_keeps_the_full_number(client: TestClient) -> None:
    student = token(client, NEW_STUDENT)
    assert login(client, NEW_STUDENT)["access_token"]
    assert get(client, student, "/me")["phone_last4"] == NEW_STUDENT[-4:]

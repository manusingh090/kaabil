"""Village Missions: accept, photo proof with the Proof Checker's advice, mentor sign-off, ledger,
Proof of Skill on the Kaabil Card. The mentor always decides; photos stay with student and mentor."""

import io
import random
from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image, PngImagePlugin
from pymongo import MongoClient

from kaabil.core.config import Settings
from kaabil.integrations.agents.others import PhotoCheckOut
from kaabil.integrations.agents.proof import IST, dhash, hash_distance, read_photo
from kaabil.main import create_app
from kaabil.models import Mission
from kaabil.repositories.mongo import to_mongo
from kaabil.shared.common import Model
from kaabil.shared.missions import ProofCheck
from scripts.seed_missions import read_missions
from tests.agent_fakes import FakeApi
from tests.conftest import MONGO_URL
from tests.mentor_helpers import OTHER_MENTOR, join_group, make_mentor, student_with_mentor
from tests.test_chat_api import bearer, login
from tests.test_chat_api import settings as settings
from tests.test_teacher_api import STUDENT, save_profile
from tests.test_teacher_api import api as api

OTHER_STUDENT = "+919800000002"
MISSION = "water_tank_check"


class FakeVision:
    """Stands in for the vision model; records what it was asked."""

    def __init__(self, answer: PhotoCheckOut | None) -> None:
        self.answer = answer
        self.calls: list[str] = []

    async def see[T: Model](self, system: str, context: str, image_jpeg: bytes, schema: type[T]) -> T:
        self.calls.append(context)
        if self.answer is None:
            raise RuntimeError("provider down")
        return schema.model_validate(self.answer.model_dump())


def photo(
    seed: int = 1,
    *,
    taken_at: datetime | None = None,
    gps: bool = True,
    camera: bool = True,
    software: str | None = None,
    size: tuple[int, int] = (1600, 1200),
    fmt: str = "JPEG",
    xmp: bytes | None = None,
    text: dict[str, str] | None = None,
    at: tuple[float, float] | None = None,
    gps_accuracy: float | None = None,
    offset: str | None = None,
) -> bytes:
    """A noisy test photo (so each seed hashes differently), with camera, GPS and time in its record,
    like a phone's photo."""
    rng = random.Random(seed)
    image = Image.frombytes("RGB", (64, 48), bytes(rng.randrange(256) for _ in range(64 * 48 * 3)))
    image = image.resize(size, Image.Resampling.NEAREST)
    exif = Image.Exif()
    if camera:
        exif[271], exif[272] = "samsung", "SM-A155F"
    if software:
        exif[305] = software
    if gps:
        lat, lng = at or (18.52, 73.858333)
        exif[0x8825] = {
            1: "N" if lat >= 0 else "S",
            2: (float(int(abs(lat))), float(int(abs(lat) * 60 % 60)), round(abs(lat) * 3600 % 60, 3)),
            3: "E" if lng >= 0 else "W",
            4: (float(int(abs(lng))), float(int(abs(lng) * 60 % 60)), round(abs(lng) * 3600 % 60, 3)),
            **({31: gps_accuracy} if gps_accuracy is not None else {}),
        }
    stamp = taken_at or datetime.now(IST)
    if offset is None:
        exif[0x8769] = {36867: stamp.astimezone(IST).strftime("%Y:%m:%d %H:%M:%S")}
    else:
        exif[0x8769] = {36867: stamp.strftime("%Y:%m:%d %H:%M:%S"), 0x9011: offset}
    out = io.BytesIO()
    if fmt == "PNG":
        info = PngImagePlugin.PngInfo()
        for key, value in (text or {}).items():
            info.add_text(key, value)
        image.save(out, "PNG", pnginfo=info)
    else:
        image.save(out, "JPEG", exif=exif, **({"xmp": xmp} if xmp else {}))
    return out.getvalue()


def with_app11(jpeg: bytes, payload: bytes) -> bytes:
    """Insert an APP11 segment (where C2PA Content Credentials live) after the JPEG start marker."""
    segment = b"\xff\xeb" + (len(payload) + 2).to_bytes(2, "big") + payload
    return jpeg[:2] + segment + jpeg[2:]


@pytest.fixture
def client(settings: Settings, api: FakeApi) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as test_client:
        with MongoClient[dict[str, Any]](MONGO_URL) as mongo:
            catalogue = read_missions()
            for entry in catalogue.missions:
                mission = Mission.model_validate(
                    {"_id": entry.id, "entry": entry, "catalogue_version": catalogue.version}
                )
                mongo[settings.mongo_db]["missions"].insert_one(to_mongo(mission))
        test_client.app.state.vision = None  # type: ignore[attr-defined]
        yield test_client


def student_in_class(client: TestClient, settings: Settings, phone: str = STUDENT) -> tuple[str, str]:
    """A mentor with an open group, and a student who joined it: (mentor token, student token)."""
    return student_with_mentor(client, settings, phone)


def notices(client: TestClient, token: str, kind: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = client.get("/notifications", headers=bearer(token)).json()["items"]
    return [n for n in items if n["kind"] == kind]


def send_photo(client: TestClient, token: str, data: bytes, mission: str = MISSION) -> Any:
    return client.post(
        f"/missions/{mission}/proof",
        files={"photo": ("proof.jpg", data, "image/jpeg")},
        headers=bearer(token),
    )


def to_sign(client: TestClient, mentor: str) -> list[dict[str, Any]]:
    response = client.get("/mentor/missions", headers=bearer(mentor))
    assert response.status_code == 200, response.text
    body: list[dict[str, Any]] = response.json()
    return body


# ---------------------------------------------------------------- photo checks in code


def test_photo_record_gives_gps_and_time_then_is_removed() -> None:
    when = datetime(2026, 11, 25, 10, 30, tzinfo=IST)
    result = read_photo(photo(taken_at=when))
    assert (result.lat, result.lng) == (18.52, 73.858333)
    assert result.taken_at == when
    stored = Image.open(io.BytesIO(result.jpeg))
    assert max(stored.size) == 1280, "resized"
    assert dict(stored.getexif()) == {}, "the stored copy has no location or time record"
    assert read_photo(photo(gps=False)).lat is None


def test_metadata_gives_camera_software_and_editing_app() -> None:
    meta = read_photo(photo(software="Adobe Photoshop 25.0 (Windows)")).meta
    assert meta.camera == "samsung SM-A155F"
    assert meta.software == "Adobe Photoshop 25.0 (Windows)"
    assert meta.edited_with == "Adobe Photoshop 25.0 (Windows)"
    assert meta.ai_tool is None and meta.content_credentials is False
    plain = read_photo(photo(software="A155FXXU1AXB1")).meta
    assert plain.edited_with is None, "a phone's firmware version is not an editing app"


@pytest.mark.parametrize(
    ("data", "tool"),
    [
        (
            photo(
                camera=False,
                fmt="PNG",
                text={"parameters": "a water tank\nSteps: 20, Sampler: Euler a, CFG scale: 7"},
            ),
            "Stable Diffusion (its prompt is saved in the file)",
        ),
        (
            photo(
                camera=False, fmt="PNG", text={"prompt": '{"3": {"class_type": "KSampler"}, "ComfyUI": 1}'}
            ),
            "ComfyUI",
        ),
        (
            photo(
                camera=False,
                xmp=b"<x:xmpmeta><rdf:Description Iptc4xmpExt:DigitalSourceType="
                b'"http://cv.iptc.org/newscodes/digitalsourcetype/trainedAlgorithmicMedia"/></x:xmpmeta>',
            ),
            "an AI generator (IPTC label)",
        ),
        (photo(camera=False, software="Midjourney v6"), "Midjourney"),
        (photo(camera=False, xmp="<xmp:CreatorTool>DALL·E 3</xmp:CreatorTool>".encode()), "DALL-E"),
        (with_app11(photo(camera=False), b"JP\x00\x01jumb c2pa c2pa.actions Adobe Firefly"), "Adobe Firefly"),
    ],
)
def test_metadata_that_names_an_ai_tool_is_found(data: bytes, tool: str) -> None:
    assert read_photo(data).meta.ai_tool == tool


def test_content_credentials_alone_are_noted_but_are_not_ai() -> None:
    meta = read_photo(with_app11(photo(), b"JP\x00\x01jumb c2pa.claim Samsung Galaxy camera")).meta
    assert meta.content_credentials is True and meta.ai_tool is None


def test_ai_verdict_and_flags() -> None:
    base = {
        "shows_task": "met",
        "ai_checked": True,
        "gps": "present",
        "time": "met",
        "camera": "samsung SM-A155F",
    }
    assert ProofCheck.model_validate(base).ai_generated == "no_signs"
    assert ProofCheck.model_validate(base).flags() == []
    likely = ProofCheck.model_validate({**base, "camera": None, "ai_tool": "Midjourney"})
    assert likely.ai_generated == "likely"
    assert likely.flags() == ["The photo's own record says it was made by Midjourney"]
    looks = ProofCheck.model_validate({**base, "looks_ai_made": "yes", "ai_clues": "warped sign text"})
    assert looks.flags() == ["It may be AI-made: warped sign text"]
    sized = ProofCheck.model_validate({**base, "camera": None, "ai_size": True})
    assert sized.ai_generated == "possible"
    assert (
        sized.flags()[0] == "It may be AI-made: its size matches AI image tools and it has no camera details"
    )
    assert ProofCheck.model_validate({**base, "ai_size": True}).ai_generated == "no_signs", (
        "a camera says phone"
    )
    stored = likely.model_dump(mode="json")
    assert stored["ai_generated"] == "likely"
    assert ProofCheck.model_validate(stored) == likely, "the stored copy reads back"


def test_a_resized_copy_hashes_close_and_another_photo_does_not() -> None:
    original = Image.open(io.BytesIO(photo(1)))
    smaller = original.resize((800, 600))
    assert hash_distance(dhash(original), dhash(smaller)) <= 6
    assert hash_distance(dhash(original), dhash(Image.open(io.BytesIO(photo(2))))) > 6


# ---------------------------------------------------------------- the whole flow


def test_mission_from_photo_to_proof_of_skill(client: TestClient, settings: Settings) -> None:
    student_alone = login(client, OTHER_STUDENT)["access_token"]
    listed = client.get("/missions", headers=bearer(student_alone)).json()
    assert listed["has_mentor"] is False and len(listed["missions"]) == 8
    refused = client.post(f"/missions/{MISSION}/accept", headers=bearer(student_alone))
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "join_mentor_first"

    mentor, student = student_in_class(client, settings)
    save_profile(client, student)
    accepted = client.post(f"/missions/{MISSION}/accept?lang=hi", headers=bearer(student))
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["status"] == "accepted"
    assert accepted.json()["title"] == "गाँव की पानी की टंकी की जाँच"
    assert accepted.json()["pay"] == {"student": 70, "mentor": 10, "kaabil": 20}

    proof = photo(7)
    sent = send_photo(client, student, proof)
    assert sent.status_code == 200, sent.text
    assert sent.json()["status"] == "submitted"
    assert send_photo(client, student, proof).status_code == 200, "the same photo again is a safe retry"
    assert send_photo(client, student, photo(8)).json()["error"]["code"] == "waiting_for_mentor"

    [alert] = notices(client, mentor, "mission_to_sign")
    assert alert["text"].endswith("sent a photo for Check the village water tank. Please check it.")
    assert alert["target"]["screen"] == "missions_to_sign"
    [review] = to_sign(client, mentor)
    assert review["cohort_name"] == "Meena's group"
    check = review["check"]
    assert check["gps"] == "present" and check["time"] == "met" and check["reused"] is False
    assert check["ai_checked"] is False
    assert review["flags"] == ["The AI photo check was unavailable; please look carefully"]

    task_id = review["task_id"]
    shown = client.get(f"/missions/tasks/{task_id}/photo", headers=bearer(mentor))
    assert shown.status_code == 200 and shown.headers["content-type"] == "image/jpeg"
    assert client.get(f"/missions/tasks/{task_id}/photo", headers=bearer(student)).status_code == 200
    other_mentor, _ = make_mentor(client, settings, OTHER_MENTOR, "Ravi")
    for stranger in (student_alone, other_mentor):
        assert client.get(f"/missions/tasks/{task_id}/photo", headers=bearer(stranger)).status_code == 404

    decide = f"/mentor/missions/{task_id}/decide"
    assert client.post(decide, json={"decision": "redo"}, headers=bearer(mentor)).status_code == 422
    assert client.post(decide, json={"decision": "approve"}, headers=bearer(other_mentor)).status_code == 404
    redo = client.post(decide, json={"decision": "redo", "note": "Show the taps too"}, headers=bearer(mentor))
    assert redo.json()["status"] == "redo"
    mine = client.get("/missions", headers=bearer(student)).json()["missions"][0]
    assert (mine["id"], mine["status"], mine["mentor_note"]) == (MISSION, "redo", "Show the taps too")
    [told] = notices(client, student, "mission_decided")
    assert told["text"].endswith("Show the taps too") and told["target"]["screen"] == "mission"

    assert send_photo(client, student, photo(9)).json()["status"] == "submitted"
    [review] = to_sign(client, mentor)
    assert review["attempts"] == 2
    approved = client.post(decide, json={"decision": "approve"}, headers=bearer(mentor))
    assert approved.json() == {
        "task_id": task_id,
        "status": "approved",
        "student_rupees": 70,
        "mentor_rupees": 10,
    }
    assert client.post(decide, json={"decision": "approve"}, headers=bearer(mentor)).status_code == 409
    assert send_photo(client, student, photo(10)).json()["error"]["code"] == "mission_done"

    earnings = client.get("/missions", headers=bearer(student)).json()["earnings"]
    assert earnings == {"approved": 1, "owed": 0, "held_for_guardian": 70}, "age unknown: held for a guardian"
    with MongoClient[dict[str, Any]](MONGO_URL) as mongo:
        ledger = list(mongo[settings.mongo_db]["ledger"].find({"task_id": task_id}))
    assert sorted((e["payee"], e["rupees"], e["status"]) for e in ledger) == [
        ("kaabil", 20, "fee"),
        ("mentor", 10, "owed"),
        ("student", 70, "held_for_guardian"),
    ]

    profile = client.get("/profile/me?lang=mr", headers=bearer(student)).json()
    assert [(p["mission_id"], p["skill"]) for p in profile["proofs"]] == [(MISSION, "क्षेत्र सर्वेक्षण")]
    share = profile["card"]["share_code"]
    public = client.get(f"/cards/{share}").json()
    assert public["proofs"][0]["title"] == "Check the village water tank"
    assert "photo" not in str(public).lower()


def test_ai_advice_and_reused_photo_are_flagged_for_the_mentor(
    client: TestClient, settings: Settings
) -> None:
    vision = FakeVision(
        PhotoCheckOut(shows_task="not_met", what_it_shows="A selfie indoors", faces_present=True)
    )
    client.app.state.vision = vision  # type: ignore[attr-defined]
    mentor, student = student_in_class(client, settings)
    other = login(client, OTHER_STUDENT)["access_token"]
    cohort_id = client.get("/cohorts/mine", headers=bearer(mentor)).json()[0]["id"]
    join_group(client, other, cohort_id)

    old = datetime.now(IST) - timedelta(days=30)
    assert send_photo(client, student, photo(3, taken_at=old, gps=False)).status_code == 200
    assert send_photo(client, other, photo(3), mission="streetlight_audit").status_code == 200
    assert "The photo should show: A village water tank" in vision.calls[0]

    reviews = {r["mission_id"]: r for r in to_sign(client, mentor)}
    first = reviews[MISSION]
    assert first["check"]["ai_checked"] is True and first["check"]["what_it_shows"] == "A selfie indoors"
    assert first["flags"] == [
        "The AI thinks the photo does not show the task",
        "The photo looks older than the mission",
        "People's faces are visible; the photo is shown only to you and the student",
        "No location in the photo or from the phone",
    ]
    assert first["check"]["look"] == "closely"
    assert first["check"]["summary"] == "Look closely: 2 things to check"
    assert reviews["streetlight_audit"]["check"]["reused"] is True
    assert reviews["streetlight_audit"]["check"]["reused_from"] == "other_student"
    assert reviews["streetlight_audit"]["flags"][0] == (
        "Another student sent this photo (or one very like it) before"
    )


def test_an_ai_made_photo_is_flagged_first_for_the_mentor(client: TestClient, settings: Settings) -> None:
    vision = FakeVision(
        PhotoCheckOut(
            shows_task="met",
            what_it_shows="A water tank",
            faces_present=False,
            looks_ai_made="yes",
            ai_clues="nonsense lettering on the tank",
        )
    )
    client.app.state.vision = vision  # type: ignore[attr-defined]
    mentor, student = student_in_class(client, settings)
    made = photo(
        11, camera=False, gps=False, fmt="PNG", text={"parameters": "tank\nSteps: 30, Sampler: DPM++"}
    )
    assert send_photo(client, student, made).status_code == 200
    [review] = to_sign(client, mentor)
    check = review["check"]
    assert check["ai_tool"] == "Stable Diffusion (its prompt is saved in the file)"
    assert check["looks_ai_made"] == "yes" and check["ai_generated"] == "likely"
    assert (
        review["flags"][0]
        == "The photo's own record says it was made by Stable Diffusion (its prompt is saved in the file)"
    )


def test_ai_failure_never_blocks_the_proof(client: TestClient, settings: Settings) -> None:
    client.app.state.vision = FakeVision(None)  # type: ignore[attr-defined]
    mentor, student = student_in_class(client, settings)
    assert send_photo(client, student, photo(4)).json()["status"] == "submitted"
    assert to_sign(client, mentor)[0]["check"]["ai_checked"] is False


def test_adult_share_is_owed_and_bad_uploads_are_refused(client: TestClient, settings: Settings) -> None:
    mentor, student = student_in_class(client, settings)
    save_profile(client, student)
    facts = {"facts": [{"key": "age", "value": 20}]}
    assert client.post("/profile/me/facts", json=facts, headers=bearer(student)).status_code == 200

    bad = send_photo(client, student, b"not a picture")
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "not_a_photo"
    assert client.post("/missions/no_such_mission/accept", headers=bearer(student)).status_code == 404

    send_photo(client, student, photo(5))
    task_id = to_sign(client, mentor)[0]["task_id"]
    client.post(f"/mentor/missions/{task_id}/decide", json={"decision": "approve"}, headers=bearer(mentor))
    earnings = client.get("/missions", headers=bearer(student)).json()["earnings"]
    assert earnings == {"approved": 1, "owed": 70, "held_for_guardian": 0}


def test_deleting_the_profile_removes_mission_photos(client: TestClient, settings: Settings) -> None:
    mentor, student = student_in_class(client, settings)
    save_profile(client, student)
    send_photo(client, student, photo(6))
    task_id = to_sign(client, mentor)[0]["task_id"]
    assert client.delete("/profile/me", headers=bearer(student)).status_code == 204
    assert client.get(f"/missions/tasks/{task_id}/photo", headers=bearer(student)).status_code == 404


# ---------------------------------------------------------------- the vision call and traces


def test_vision_call_sends_the_photo_to_vision_models_and_traces_never_hold_it() -> None:
    import asyncio
    import json

    import httpx

    from kaabil.integrations.openrouter import OpenRouterClient
    from kaabil.integrations.tracing import sanitize

    seen: list[tuple[str, Any]] = []

    def respond(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append((body["model"], body["messages"][1]["content"]))
        answer = {"shows_task": "met", "what_it_shows": "A water tank", "faces_present": False}
        status = 503 if body["model"] == "vision-model" else 200
        return httpx.Response(
            status, json={"choices": [{"message": {"content": json.dumps(answer)}, "finish_reason": "stop"}]}
        )

    async def work() -> PhotoCheckOut:
        vision_client = OpenRouterClient(
            "test-key",
            decider_model="decider",
            profile_model="profile-vl",
            fallback_model="text-only",
            vision_model="vision-model",
            max_retries=0,
            transport=httpx.MockTransport(respond),
        )
        try:
            return await vision_client.see("system", "Task: tank", b"\xff\xd8jpeg", PhotoCheckOut)
        finally:
            await vision_client.aclose()

    assert asyncio.run(work()).what_it_shows == "A water tank"
    assert [model for model, _ in seen] == ["vision-model", "profile-vl"], "never the text-only fallback"
    content = seen[0][1]
    assert content[0] == {"type": "text", "text": "Task: tank"}
    assert content[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert sanitize({"content": content})["content"][1]["image_url"]["url"] == {
        "data_url_chars": len(content[1]["image_url"]["url"])
    }

"""A signed Twilio callback through durable intake, owner review and the authenticated student feed."""

import asyncio
import base64
import hashlib
import hmac
import shutil
import subprocess
import time
from typing import Any
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient

from kaabil.core.config import Settings
from kaabil.core.http import ApiError
from kaabil.integrations.whatsapp_relay import (
    InboxEvent,
    VoiceNoteError,
    WebhookInbox,
    decode_note,
    describe_media_link,
    download_vonage_note,
    lookup_audio,
    media_id,
)
from kaabil.main import create_app, create_webhook_app
from kaabil.services import employer_job_service as job_service
from kaabil.shared.jobs import JobDraft
from tests.conftest import MONGO_URL
from tests.test_chat_api import bearer, login
from tests.wav import silent_wav, wav_seconds

ACCOUNT = "AC" + "1" * 32
MSG = "MM" + "2" * 32
MEDIA = "ME" + "3" * 32
PATH = "/webhooks/twilio/whatsapp"
URL = "https://sandbox.example" + PATH
PHONE = "+919800000002"
MEDIA_URL = f"https://api.twilio.com/2010-04-01/Accounts/{ACCOUNT}/Messages/{MSG}/Media/{MEDIA}"


def fields() -> dict[str, str]:
    return {
        "AccountSid": ACCOUNT,
        "MessageSid": MSG,
        "From": f"whatsapp:{PHONE}",
        "To": "whatsapp:+15550101010",
        "MediaContentType0": "audio/ogg; codecs=opus",
        "NumMedia": "1",
        "MediaUrl0": MEDIA_URL,
        "Body": "",
    }


def signed(form: dict[str, str]) -> dict[str, str]:
    material = URL + "".join(k + form[k] for k in sorted(form))
    sig = base64.b64encode(hmac.new(b"fixture-token", material.encode(), hashlib.sha1).digest()).decode()
    return {"X-Twilio-Signature": sig}


def test_media_must_belong_to_the_signed_account_and_message() -> None:
    assert media_id(ACCOUNT, MSG, MEDIA_URL) == MEDIA
    assert media_id(ACCOUNT, MSG, MEDIA_URL + ".json") == MEDIA
    assert media_id(ACCOUNT, MSG, MEDIA_URL + "?private=query") == MEDIA
    assert media_id(ACCOUNT, MSG, MEDIA_URL.replace("api.twilio.com", "invalid.example")) is None
    assert media_id(ACCOUNT, MSG, MEDIA_URL.replace("api.twilio.com", "bad@api.twilio.com")) is None
    assert media_id(ACCOUNT, "SM" + "4" * 32, MEDIA_URL) is None


def test_media_link_diagnostic_excludes_private_values() -> None:
    assert describe_media_link(ACCOUNT, MSG, None) == "field absent"
    assert describe_media_link(ACCOUNT, MSG, "") == "field empty"
    url = MEDIA_URL.replace(ACCOUNT, "AC" + "a" * 32) + "?token=secret"
    assert describe_media_link(ACCOUNT, MSG, url) == (
        "Twilio API, media resource, different account, same message, query present"
    )
    assert describe_media_link(ACCOUNT, MSG, "https://example.com/private?secret") == (
        "other host, other path, query present"
    )


def test_resolve_one_account_owned_audio_attachment() -> None:
    row = {"account_sid": ACCOUNT, "parent_sid": MSG, "sid": MEDIA, "content_type": "audio/ogg"}
    url = MEDIA_URL.rsplit("/", 2)[0] + "/Media.json"
    request = httpx.Request("GET", url)
    with patch.object(httpx.AsyncClient, "get", new_callable=AsyncMock) as get:
        get.return_value = httpx.Response(200, json={"media_list": [row]}, request=request)
        assert asyncio.run(lookup_audio(ACCOUNT, "fixture", MSG)) == MEDIA
        get.assert_awaited_once_with(url, auth=(ACCOUNT, "fixture"), params={"PageSize": 2})
        for rows in ([], [row, row], [{**row, "account_sid": "other"}], [{**row, "parent_sid": "other"}]):
            get.return_value = httpx.Response(200, json={"media_list": rows}, request=request)
            with pytest.raises(VoiceNoteError, match="single audio"):
                asyncio.run(lookup_audio(ACCOUNT, "fixture", MSG))
        get.return_value = httpx.Response(403, request=request)
        with pytest.raises(VoiceNoteError, match="HTTP 403"):
            asyncio.run(lookup_audio(ACCOUNT, "fixture", MSG))


def test_hosted_events_are_acked_after_durable_intake() -> None:
    inbox = AsyncMock(spec=WebhookInbox)
    form = fields()
    signature = signed(form)["X-Twilio-Signature"]
    inbox.next_event.return_value = InboxEvent(form, signature, "lease")
    service = AsyncMock(spec=job_service.EmployerJobService)

    service.receive.side_effect = RuntimeError("database offline")
    with pytest.raises(RuntimeError):
        asyncio.run(job_service.EmployerJobService.receive_next(service, inbox))
    inbox.ack.assert_not_awaited()
    service.receive.side_effect = None
    assert asyncio.run(job_service.EmployerJobService.receive_next(service, inbox))
    service.receive.assert_awaited_with(form, signature)
    inbox.ack.assert_awaited_once_with("lease")

    inbox.ack.reset_mock()
    service.receive.side_effect = ApiError(403, "invalid_signature", "Invalid signature")
    assert asyncio.run(job_service.EmployerJobService.receive_next(service, inbox))
    inbox.ack.assert_awaited_once_with("lease")
    inbox.next_event.return_value = None
    assert not asyncio.run(job_service.EmployerJobService.receive_next(service, inbox))


def test_vonage_media_only_follows_provider_media_urls() -> None:
    media = "https://api-us.nexmo.com/v3/media/a25358bb-4250-4449-a0fa-c3abf87221f2"

    def redirect(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == media
        assert "authorization" not in request.headers
        return httpx.Response(302, headers={"Location": "https://example.org/file"})

    client = httpx.AsyncClient(transport=httpx.MockTransport(redirect))
    with (
        patch("kaabil.integrations.whatsapp.httpx.AsyncClient", return_value=client),
        pytest.raises(VoiceNoteError, match="supported Vonage media URL"),
    ):
        asyncio.run(download_vonage_note(media))


def test_vonage_voice_to_confirmed_job(mongo_db_name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    app = create_app(Settings(env="test", mongo_db=mongo_db_name, mongo_url=MONGO_URL))
    msg = "fc99e1fe-91a1-4093-a0f0-6aa86392b674"
    media = "https://api-eu.nexmo.com/v3/media/" + msg
    form = {"message_uuid": msg, "from": PHONE[1:], "to": "14157386102", "media_url": media}
    fetch = AsyncMock(return_value=silent_wav(1))
    monkeypatch.setattr(job_service, "download_vonage_note", fetch)
    monkeypatch.setattr(job_service, "decode_note", lambda data: data)
    with TestClient(app) as client, MongoClient[dict[str, Any]](MONGO_URL) as mongo:
        owner = login(client, PHONE)
        owner_headers = bearer(owner["access_token"])
        student_headers = bearer(login(client)["access_token"])
        db = mongo[mongo_db_name]
        jobs = app.state.employer_jobs
        assert client.portal is not None
        inbox = AsyncMock(spec=WebhookInbox)
        inbox.next_event.return_value = InboxEvent(form, "", "receipt", "vonage")
        client.portal.call(jobs.receive_next, inbox)
        assert db.employer_jobs.count_documents({}) == 0
        db.users.update_one(
            {"_id": owner["user"]["id"]}, {"$set": {"role": "partner", "partner_type": "employer"}}
        )
        details = JobDraft(
            shop="Gupta Kirana",
            village="Rampur",
            role="Helper",
            days="Mon-Sat",
            hours="4-8 pm",
            openings=1,
            pay=6000,
            period="month",
        )
        jobs.voice = AsyncMock()
        jobs.voice.transcribe.return_value = "One helper at Gupta Kirana in Rampur."
        jobs.agent = AsyncMock()
        jobs.agent.structured.return_value = details
        for _ in range(2):
            client.portal.call(jobs.receive_next, inbox)
        assert client.portal.call(jobs.prepare_one)
        assert not client.portal.call(jobs.prepare_one)
        fetch.assert_awaited_once_with(media)
        stored = db.employer_jobs.find_one({"message_sid": "vonage:" + msg})
        assert stored is not None and stored["media_url"] is None
        drafts = client.get("/employer/jobs", headers=owner_headers).json()
        assert len(drafts) == 1 and drafts[0]["transcript"] and drafts[0]["details"] == details.model_dump()
        assert client.get("/jobs", headers=student_headers).json() == []
        published = client.post(
            f"/employer/jobs/{drafts[0]['id']}/publish", headers=owner_headers, json=drafts[0]["details"]
        )
        assert published.status_code == 200
        assert client.get("/jobs", headers=student_headers).json()[0]["details"] == details.model_dump()


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg is a runtime requirement for voice notes")
def test_ogg_opus_and_duration_limit() -> None:
    encoded = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", "pipe:0", "-c:a", "libopus", "-f", "ogg", "pipe:1"],
        input=silent_wav(1),
        capture_output=True,
        check=True,
    ).stdout
    assert wav_seconds(decode_note(encoded)) == pytest.approx(1, abs=0.02)
    with pytest.raises(VoiceNoteError, match="30 seconds"):
        decode_note(silent_wav(32))
    with pytest.raises(VoiceNoteError, match="could not be read"):
        decode_note(b"invalid")


def test_voice_to_confirmed_job(mongo_db_name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(
        env="test",
        mongo_url=MONGO_URL,
        mongo_db=mongo_db_name,
        twilio_account_sid=ACCOUNT,
        twilio_auth_token="fixture-token",
        twilio_webhook_url=URL,
    )
    app = create_app(settings)
    with (
        TestClient(app) as client,
        TestClient(create_webhook_app(settings)) as listener,
        MongoClient[dict[str, Any]](MONGO_URL) as mongo,
    ):
        db = mongo[mongo_db_name]
        voice = AsyncMock()
        voice.transcribe.return_value = "एक हेल्पर चाहिए, पाँच हज़ार।"
        agent = AsyncMock()
        agent.structured.return_value = JobDraft(role="हेल्पर", pay=5000)
        app.state.employer_jobs.voice = voice
        app.state.employer_jobs.agent = agent
        fetch = AsyncMock(return_value=b"sample")
        monkeypatch.setattr(job_service, "download_note", fetch)
        monkeypatch.setattr(job_service, "decode_note", lambda _: silent_wav(1))
        owner = login(client, PHONE)
        other = login(client, "+919800000003")
        student = bearer(login(client)["access_token"])
        employers = [owner["user"]["id"], other["user"]["id"]]
        owner_headers, other_headers = bearer(owner["access_token"]), bearer(other["access_token"])
        form = fields()
        assert listener.post("/auth/verify").status_code == 404
        assert listener.get("/employer/jobs").status_code == 404
        assert listener.post(PATH, data=form).status_code == 403
        assert listener.post(PATH, data=form, headers=signed(form)).status_code == 204
        assert db.employer_jobs.count_documents({}) == 0  # students cannot create vacancies by WhatsApp
        db.users.update_many(
            {"_id": {"$in": employers}}, {"$set": {"role": "partner", "partner_type": "employer"}}
        )
        image = {**form, "MediaContentType0": "image/jpeg"}
        assert listener.post(PATH, data=image, headers=signed(image)).status_code == 204
        assert db.employer_jobs.count_documents({}) == 0
        for _ in range(2):
            assert listener.post(PATH, data=form, headers=signed(form)).status_code == 204
        deadline = time.monotonic() + 10  # the separate main API worker polls MongoDB every 5 seconds
        while time.monotonic() < deadline:
            drafts = client.get("/employer/jobs", headers=owner_headers).json()
            if drafts and drafts[0]["status"] == "draft":
                break
            time.sleep(0.1)
        assert len(drafts) == 1
        draft = drafts[0]
        assert draft["status"] == "draft" and draft["transcript"] == voice.transcribe.return_value
        assert draft["details"]["pay"] == 5000 and draft["details"]["period"] is None
        fetch.assert_awaited_once_with(ACCOUNT, "fixture-token", MSG, MEDIA)
        assert client.get("/jobs", headers=student).json() == []
        assert client.get("/employer/jobs", headers=student).status_code == 403
        assert client.get("/employer/jobs", headers=other_headers).json() == []
        publish = f"/employer/jobs/{draft['id']}/publish"
        assert client.post(publish, json=draft["details"], headers=owner_headers).status_code == 422
        details = dict(
            draft["details"],
            shop="Gupta Kirana",
            village="Rampur",
            days="Mon-Sat",
            hours="4-8 pm",
            openings=1,
            pay=6000,
            period="month",
        )
        assert client.post(publish, json=details, headers=other_headers).status_code == 409
        for _ in range(2):
            assert client.post(publish, json=details, headers=owner_headers).status_code == 200
        listing = {"id": draft["id"], "details": details, "interested": False, "hire_status": None}
        [shown] = client.get("/jobs", headers=student).json()
        assert {k: shown[k] for k in listing} == listing
        assert shown["employer_phone"] is None
        interest = f"/jobs/{draft['id']}/interest"
        for _ in range(2):
            assert client.post(interest, headers=student).status_code == 204
        assert client.get("/employer/jobs", headers=owner_headers).json()[0]["interested_count"] == 1
        assert client.get("/jobs", headers=student).json()[0]["interested"]
        assert client.post(f"/employer/jobs/{draft['id']}/close", headers=owner_headers).status_code == 204
        assert client.get("/jobs", headers=student).json() == []
        assert client.post(interest, headers=student).status_code == 404
        assert db.employer_jobs.count_documents({}) == 1

        receipt = {**form, "MessageSid": "MM" + "5" * 32, "MediaUrl0": ""}
        lookup = AsyncMock(side_effect=VoiceNoteError("Twilio denied access to the recording (HTTP 403)."))
        monkeypatch.setattr(job_service, "lookup_audio", lookup)
        assert client.post(PATH, data=receipt, headers=signed(receipt)).status_code == 204
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            latest = client.get("/employer/jobs", headers=owner_headers).json()[0]
            if latest["status"] == "draft":
                break
            time.sleep(0.05)
        assert latest["status"] == "draft" and "HTTP 403" in latest["note"]
        lookup.assert_awaited_once_with(ACCOUNT, "fixture-token", receipt["MessageSid"])
        assert latest["transcript"] == "" and client.get("/jobs", headers=student).json() == []
        fetch.assert_awaited_once()
        attach = f"/employer/jobs/{latest['id']}/audio"
        file = {"audio": ("voice-note.ogg", b"audio", "audio/ogg")}
        assert listener.post(attach, files=file, headers=owner_headers).status_code == 404
        assert client.post(attach, files=file, headers=student).status_code == 403
        assert client.post(attach, files=file, headers=other_headers).status_code == 409
        assert client.post(attach, files=file, headers=owner_headers).status_code == 204
        restored = client.get("/employer/jobs", headers=owner_headers).json()[0]
        assert restored["id"] == latest["id"] and restored["status"] == "draft"
        assert restored["transcript"] == voice.transcribe.return_value
        assert restored["details"]["pay"] == 5000 and restored["note"] == ""
        assert client.post(attach, files=file, headers=owner_headers).status_code == 409
        assert client.get("/jobs", headers=student).json() == []
        fetch.assert_awaited_once()

        lookup.side_effect = None
        lookup.return_value = MEDIA
        recovered_form = {**receipt, "MessageSid": "SM" + "6" * 32}
        assert client.post(PATH, data=recovered_form, headers=signed(recovered_form)).status_code == 204
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            recovered = client.get("/employer/jobs", headers=owner_headers).json()[0]
            if recovered["status"] == "draft":
                break
            time.sleep(0.05)
        assert recovered["id"] != restored["id"] and recovered["status"] == "draft"
        assert recovered["transcript"] == voice.transcribe.return_value
        assert recovered["details"]["pay"] == 5000
        fetch.assert_awaited_with(ACCOUNT, "fixture-token", recovered_form["MessageSid"], MEDIA)
        assert client.get("/jobs", headers=student).json() == []

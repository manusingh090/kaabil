"""Run actual HTTP, authentication, graph checkpoints and repositories against throwaway MongoDBs."""

import asyncio
import threading
import uuid
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from typing import Any, Protocol

import jwt
import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient

from kaabil.core.config import OpenRouterSettings, Settings
from kaabil.integrations.openrouter import OpenRouterError
from kaabil.integrations.sarvam import Transcript
from kaabil.main import create_app
from kaabil.services.voice_service import VoiceService
from kaabil.shared.common import Lang, Model, utcnow
from tests.agent_fakes import GOAL, PROUD, STORY, FakeApi, story_answers
from tests.conftest import MONGO_URL
from tests.wav import silent_wav


class ApiResponse(Protocol):
    @property
    def status_code(self) -> int: ...

    @property
    def text(self) -> str: ...

    def json(self) -> Any: ...


@pytest.fixture
def settings(mongo_db_name: str) -> Settings:
    return Settings(
        env="test",
        mongo_url=MONGO_URL,
        mongo_db=mongo_db_name,
        openrouter=OpenRouterSettings(api_key="test-key-no-network"),
    )


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> FakeApi:
    fake = FakeApi(story_answers())
    install_api(monkeypatch, fake)
    return fake


def install_api(monkeypatch: pytest.MonkeyPatch, fake: FakeApi) -> None:
    def factory(*args: Any, **kwargs: Any) -> FakeApi:
        return fake

    monkeypatch.setattr("kaabil.services.chat_service.OpenRouterClient", factory)


@pytest.fixture
def client(settings: Settings, api: FakeApi) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def login(client: TestClient, phone: str = "+919800000001") -> dict[str, Any]:
    response = client.post("/auth/verify", json={"phone": phone, "code": "1234", "lang": "en"})
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    return body


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def send(
    client: TestClient,
    token: str,
    *,
    thread_id: str | None = None,
    message_id: str | None = None,
    action: str = "answer",
    button: str | None = None,
    text: str | None = None,
    lang: str = "en",
    choice: str | None = None,
) -> ApiResponse:
    data = {"message_id": message_id or str(uuid.uuid4()), "lang": lang, "action": action}
    if thread_id is not None:
        data["thread_id"] = thread_id
    if button is not None:
        data["button"] = button
    if text is not None:
        data["text"] = text
    if choice is not None:
        data["choice"] = choice
    return client.post("/chat/turn", data=data, headers=bearer(token))


def interview(client: TestClient, token: str) -> str:
    opening = send(client, token, action="start", button="profile")
    assert opening.status_code == 200
    thread_id: str = opening.json()["thread_id"]
    for text in (STORY, GOAL, PROUD):
        response = send(client, token, thread_id=thread_id, text=text)
        assert response.status_code == 200, response.text
    assert response.json()["stage"] == "readback"
    assert response.json()["readback"] == response.json()["reply_text"]
    return thread_id


def test_confirmed_profile_is_saved_and_readable(client: TestClient, api: FakeApi) -> None:
    identity = login(client)
    token = identity["access_token"]
    assert client.get("/profile/me", headers=bearer(token)).status_code == 404
    thread_id = interview(client, token)
    assert (
        client.get("/profile/me", headers=bearer(token)).status_code == 404
    )  # not saved before confirmation
    saved = send(client, token, thread_id=thread_id, action="agree")
    assert saved.status_code == 200 and saved.json()["stage"] == "saved"
    assert saved.json()["cards"][0]["card"]["verified"] is False
    profile = client.get("/profile/me", headers=bearer(token)).json()
    assert profile["status"] == "waiting_teacher"
    assert profile["fields"]["skills"] == ["phone repair"] and profile["facts"] == []
    assert len(api.model_calls) == 3


def test_lost_first_response_and_confirmation_replay_are_idempotent(
    client: TestClient, settings: Settings, api: FakeApi
) -> None:
    identity = login(client)
    token = identity["access_token"]
    first = send(client, token, message_id="start-message-0001", action="start", button="profile").json()
    replay = send(client, token, message_id="start-message-0001", action="start", button="profile").json()
    assert replay["thread_id"] == first["thread_id"] and replay["replayed"]
    assert not api.model_calls and not api.decision_calls
    for text in (STORY, GOAL, PROUD):
        assert send(client, token, thread_id=first["thread_id"], text=text).status_code == 200
    kwargs = {"thread_id": first["thread_id"], "message_id": "confirm-message-0001", "action": "agree"}
    assert send(client, token, **kwargs).status_code == 200
    replayed = send(client, token, **kwargs).json()
    assert replayed["replayed"] and replayed["stage"] == "saved"
    assert (
        send(client, token, thread_id=first["thread_id"], action="start", button="profile").status_code == 200
    )
    with MongoClient[dict[str, Any]](MONGO_URL) as mongo:
        profiles = mongo[settings.mongo_db]["profiles"]
        assert profiles.count_documents({"student_id": identity["user"]["id"]}) == 1
        assert profiles.find_one({"student_id": identity["user"]["id"]})["version"] == 1  # type: ignore[index]
    assert len(api.model_calls) == 3


def test_mongodb_checkpoint_survives_app_restart(settings: Settings, api: FakeApi) -> None:
    with TestClient(create_app(settings)) as first:
        token = login(first)["access_token"]
        opening = send(first, token, action="start", button="profile").json()
        tid = opening["thread_id"]
        assert send(first, token, thread_id=tid, text=STORY).json()["progress"]["asked"] == 2
    with TestClient(create_app(settings)) as restarted:
        resumed = send(restarted, token, thread_id=tid, action="start", button="profile")
        assert resumed.status_code == 200 and resumed.json()["progress"]["asked"] == 2
        assert "future" in resumed.json()["reply_text"] and len(api.model_calls) == 1
        assert send(restarted, token, thread_id=tid, text=GOAL).json()["progress"]["asked"] == 3
        assert send(restarted, token, thread_id=tid, text=PROUD).json()["stage"] == "readback"


def test_a_student_cannot_access_another_students_thread_or_replay(client: TestClient, api: FakeApi) -> None:
    token = login(client)["access_token"]
    other_token = login(client, "+919800000002")["access_token"]
    original = send(client, token, message_id="owned-message-0001", action="start", button="profile").json()
    foreign = send(client, other_token, thread_id=original["thread_id"], text=STORY)
    assert foreign.status_code == 404
    foreign_replay = send(
        client, other_token, message_id="owned-message-0001", action="start", button="profile"
    )
    assert foreign_replay.status_code == 404 and not api.model_calls and not api.decision_calls


def test_changed_duplicate_payload_and_thread_language_are_rejected(client: TestClient, api: FakeApi) -> None:
    token = login(client)["access_token"]
    original = send(client, token, message_id="same-message-0001", action="start", button="profile").json()
    conflict = send(client, token, message_id="same-message-0001", action="start", button="career")
    assert conflict.status_code == 409
    language = send(client, token, thread_id=original["thread_id"], text="नमस्ते", lang="hi")
    assert language.status_code == 409 and not api.model_calls


@pytest.mark.parametrize("action", ["agree", "change"])
def test_early_confirmation_or_correction_does_not_block_the_next_answer(
    client: TestClient, api: FakeApi, action: str
) -> None:
    token = login(client)["access_token"]
    tid = send(client, token, action="start", button="profile").json()["thread_id"]
    rejected = send(client, token, thread_id=tid, action=action)
    assert rejected.status_code == 422 and not api.model_calls and not api.decision_calls
    continued = send(client, token, thread_id=tid, text=STORY)
    assert continued.status_code == 200 and continued.json()["progress"]["asked"] == 2
    assert len(api.model_calls) == len(api.decision_calls) == 1


def test_failed_model_call_resumes_without_rerouting_or_double_progress(
    client: TestClient, api: FakeApi
) -> None:
    token = login(client)["access_token"]
    tid = send(client, token, action="start", button="profile").json()["thread_id"]
    api.outputs.appendleft(OpenRouterError("temporary model failure"))
    kwargs = {"thread_id": tid, "message_id": "failed-message-0001", "text": STORY}
    assert send(client, token, **kwargs).status_code == 503
    blocked = send(client, token, thread_id=tid, text=GOAL)
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "pending_message"
    retried = send(client, token, **kwargs)
    assert retried.status_code == 200 and retried.json()["progress"]["asked"] == 2
    assert len(api.decision_calls) == 1 and len(api.model_calls) == 2


def test_failed_delivery_reuses_completed_graph_instead_of_consuming_answer_twice(
    client: TestClient, api: FakeApi, monkeypatch: pytest.MonkeyPatch
) -> None:
    from kaabil.services.chat_service import ChatService

    token = login(client)["access_token"]
    tid = send(client, token, action="start", button="profile").json()["thread_id"]
    original = ChatService._localize
    calls = 0

    async def fail_once(self: ChatService, state: Any) -> Any:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise OpenRouterError("temporary delivery failure")
        return await original(self, state)

    monkeypatch.setattr(ChatService, "_localize", fail_once)
    kwargs = {"thread_id": tid, "message_id": "delivery-message-0001", "text": STORY}
    assert send(client, token, **kwargs).status_code == 503
    assert send(client, token, thread_id=tid, text=GOAL).status_code == 409
    recovered = send(client, token, **kwargs)
    assert recovered.status_code == 200 and recovered.json()["progress"]["asked"] == 2
    assert len(api.decision_calls) == len(api.model_calls) == 1


def test_chat_requires_authentication_and_a_student_role(client: TestClient, settings: Settings) -> None:
    assert client.post("/chat/turn", data={"message_id": "message-0001", "lang": "en"}).status_code == 401
    identity = login(client)
    with MongoClient[dict[str, Any]](MONGO_URL) as mongo:
        mongo[settings.mongo_db]["users"].update_one(
            {"_id": identity["user"]["id"]}, {"$set": {"role": "teacher"}}
        )
    assert send(client, identity["access_token"], action="start", button="profile").status_code == 403


def test_missing_key_leaves_login_available_and_reports_ai_configuration(settings: Settings) -> None:
    without_key = replace(settings, openrouter=OpenRouterSettings())
    with TestClient(create_app(without_key)) as client:
        token = login(client)["access_token"]
        response = send(client, token, action="start", button="profile")
        assert response.status_code == 503 and "OPENROUTER_API_KEY" in response.json()["error"]["message"]


def test_multipart_fields_unknown_fields_and_upload_limit(client: TestClient, api: FakeApi) -> None:
    token = login(client)["access_token"]
    response = client.post(
        "/chat/turn",
        data={
            "message_id": "unknown-field-0001",
            "lang": "en",
            "action": "start",
            "button": "profile",
            "role": "admin",
        },
        headers=bearer(token),
    )
    assert response.status_code == 422
    upload = client.post(
        "/chat/turn",
        data={"message_id": "large-audio-0001", "lang": "en"},
        files={"audio": ("answer.wav", b"a" * (4 * 1024 * 1024 + 1), "audio/wav")},
        headers=bearer(token),
    )
    assert upload.status_code == 413 and not api.model_calls


def test_hindi_text_works_with_only_openrouter_and_agents_receive_english(
    client: TestClient, api: FakeApi
) -> None:
    api.outputs.clear()
    api.outputs.extend(
        [
            {"reply_text": "आप सामान्य दिन में क्या करते हैं?", "readback": None},
            {"text": STORY},
            story_answers()[0],
            {"reply_text": "आप भविष्य में क्या करना चाहेंगे?", "readback": None},
        ]
    )
    token = login(client)["access_token"]
    opening = send(client, token, action="start", button="profile", lang="hi")
    assert opening.status_code == 200
    response = send(client, token, thread_id=opening.json()["thread_id"], text="मैं खेत में मदद करता हूँ", lang="hi")
    assert response.status_code == 200 and "भविष्य" in response.json()["reply_text"]
    assert api.decision_calls[0]["state"]["student_message"] == STORY
    assert [call["schema"] for call in api.model_calls] == [
        "LocalizedOut",
        "TranslationOut",
        "ProfileTurnOut",
        "LocalizedOut",
    ]


def test_an_oversized_translation_does_not_block_a_following_answer(client: TestClient, api: FakeApi) -> None:
    api.outputs.clear()
    api.outputs.extend(
        [
            {"reply_text": "आप सामान्य दिन में क्या करते हैं?", "readback": None},
            {"text": "x" * 4001},
            {"text": STORY},
            story_answers()[0],
            {"reply_text": "आप भविष्य में क्या करना चाहेंगे?", "readback": None},
        ]
    )
    token = login(client)["access_token"]
    tid = send(client, token, action="start", button="profile", lang="hi").json()["thread_id"]
    rejected = send(client, token, thread_id=tid, text="मैं खेत में मदद करता हूँ", lang="hi")
    assert rejected.status_code == 422 and not api.decision_calls
    continued = send(client, token, thread_id=tid, text="मैं खेत में मदद करता हूँ", lang="hi")
    assert continued.status_code == 200 and continued.json()["progress"]["asked"] == 2
    assert len(api.decision_calls) == 1


def test_personal_details_are_removed_before_models_and_message_storage(
    client: TestClient, settings: Settings, api: FakeApi
) -> None:
    identity = login(client)
    token = identity["access_token"]
    assert client.patch("/me", headers=bearer(token), json={"name": "Rahul"}).status_code == 200
    tid = send(client, token, action="start", button="profile").json()["thread_id"]
    text = f"I am Rahul. {STORY} Call +919800000001 or email rahul@example.com. Aadhaar 1234 5678 9012."
    assert send(client, token, thread_id=tid, text=text).status_code == 200
    context = str(api.decision_calls) + str(api.model_calls)
    assert "Rahul" not in context and "rahul@example.com" not in context and "9800000001" not in context
    assert identity["user"]["id"] not in context
    with MongoClient[dict[str, Any]](MONGO_URL) as mongo:
        stored = mongo[settings.mongo_db]["messages"].find_one({"thread_id": tid, "input_kind": "text"})
        assert stored is not None and "Rahul" not in stored["input_text"]
        assert "1234 5678 9012" not in stored["input_text_en"]


def test_teacher_notices_are_durable_and_duplicate_confirmation_does_not_duplicate_them(
    client: TestClient, settings: Settings, api: FakeApi
) -> None:
    identity = login(client)
    student_id = identity["user"]["id"]
    teacher = login(client, "+919800000003")["user"]["id"]
    class_id = "665f1c2ab3e4d5f6a7b8c9d9"
    with MongoClient[dict[str, Any]](MONGO_URL) as mongo:
        db = mongo[settings.mongo_db]
        db["users"].update_one({"_id": teacher}, {"$set": {"role": "teacher"}})
        db["classes"].insert_one(
            {
                "_id": class_id,
                "teacher_id": teacher,
                "name": "Class 10",
                "institution": "Village School",
                "join_code": "ABC123",
                "created_at": utcnow(),
                "updated_at": utcnow(),
            }
        )
        db["users"].update_one({"_id": student_id}, {"$set": {"class_id": class_id}})
    token = identity["access_token"]
    tid = interview(client, token)
    kwargs = {"thread_id": tid, "message_id": "teacher-notice-0001", "action": "agree"}
    assert send(client, token, **kwargs).status_code == 200
    assert send(client, token, **kwargs).json()["replayed"]
    with MongoClient[dict[str, Any]](MONGO_URL) as mongo:
        notices = list(
            mongo[settings.mongo_db]["alerts"].find({"teacher_id": teacher, "student_id": student_id})
        )
        assert len(notices) == 1 and notices[0]["kind"] == "profile_to_verify"
    second_thread = send(client, token, action="start", button="profile").json()["thread_id"]
    api.decisions.append({"answers": {"distress": {"type": "noul", "noul": 0.98}}})
    distressed = send(
        client, token, thread_id=second_thread, message_id="distress-message-0001", text="I need help"
    )
    assert distressed.status_code == 200 and distressed.json()["stage"] == "alert"
    replayed = send(
        client, token, thread_id=second_thread, message_id="distress-message-0001", text="I need help"
    )
    assert replayed.json()["replayed"]
    assert send(client, token, thread_id=second_thread, text=GOAL).status_code == 409
    with MongoClient[dict[str, Any]](MONGO_URL) as mongo:
        notices = list(
            mongo[settings.mongo_db]["alerts"].find({"teacher_id": teacher, "student_id": student_id})
        )
        assert len(notices) == 2 and {notice["kind"] for notice in notices} == {
            "profile_to_verify",
            "distress",
        }
    assert len(api.model_calls) == 3


class FakeSpeech:
    async def speech_to_text(self, audio: bytes, filename: str, lang: Lang) -> Transcript:
        return Transcript(STORY, "en-IN", None)

    async def translate(self, text: str, source: Lang, target: Lang, *, words: bool = False) -> str:
        return text

    async def text_to_speech(self, text: str, lang: Lang, pace: float = 1.0) -> bytes:
        return silent_wav(0.1)

    async def aclose(self) -> None:
        pass


def test_voice_upload_and_signed_reply_audio(
    settings: Settings, api: FakeApi, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "kaabil.services.chat_service.build_voice_service", lambda _: VoiceService(FakeSpeech())
    )
    with TestClient(create_app(settings)) as client:
        identity = login(client)
        token = identity["access_token"]
        opening = send(client, token, action="start", button="profile").json()
        response = client.post(
            "/chat/turn",
            data={"message_id": "audio-message-0001", "thread_id": opening["thread_id"], "lang": "en"},
            files={"audio": ("answer.wav", silent_wav(0.2), "audio/wav")},
            headers=bearer(token),
        )
        assert response.status_code == 200 and response.json()["progress"]["asked"] == 2
        playback = client.get(response.json()["reply_audio_url"])
        assert playback.status_code == 200 and playback.content == silent_wav(0.1)
        assert playback.headers["content-type"] == "audio/wav"
        expired = jwt.encode(
            {
                "purpose": "chat_audio",
                "student_id": identity["user"]["id"],
                "message_id": "audio-message-0001",
                "exp": utcnow() - timedelta(seconds=1),
            },
            settings.jwt_secret,
            algorithm="HS256",
        )
        assert client.get(f"/chat/audio/{expired}").status_code == 404
        assert client.get("/chat/audio/not-a-signed-token").status_code == 404


class BlockingApi(FakeApi):
    def __init__(self) -> None:
        super().__init__(story_answers())
        self.started = threading.Event()
        self.release = threading.Event()

    async def structured[T: Model](self, system: str, context: str, schema: type[T], **kwargs: Any) -> T:
        self.started.set()
        await asyncio.to_thread(self.release.wait, 5)
        return await super().structured(system, context, schema, **kwargs)


def test_concurrent_answers_are_serialized_by_mongodb_lease(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = BlockingApi()
    install_api(monkeypatch, api)
    with TestClient(create_app(settings)) as client:
        token = login(client)["access_token"]
        tid = send(client, token, action="start", button="profile").json()["thread_id"]
        with ThreadPoolExecutor(max_workers=1) as pool:
            first = pool.submit(send, client, token, thread_id=tid, text=STORY)
            try:
                assert api.started.wait(5)
                busy = send(client, token, thread_id=tid, text=GOAL)
                assert busy.status_code == 409 and busy.json()["error"]["code"] == "chat_busy"
            finally:
                api.release.set()
            assert first.result(timeout=5).status_code == 200
        assert len(api.model_calls) == 1


class DelayedApi(FakeApi):
    delay: float = 3.0

    async def structured[T: Model](self, system: str, context: str, schema: type[T], **kwargs: Any) -> T:
        await asyncio.sleep(self.delay)
        return await super().structured(system, context, schema, **kwargs)


def test_timeout_releases_lease_and_preserves_a_resumable_message(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = DelayedApi(story_answers())
    install_api(monkeypatch, api)
    with TestClient(create_app(replace(settings, chat_timeout_s=1.0))) as client:
        token = login(client)["access_token"]
        tid = send(client, token, action="start", button="profile").json()["thread_id"]
        kwargs = {"thread_id": tid, "message_id": "timeout-message-0001", "text": STORY}
        timed_out = send(client, token, **kwargs)
        assert timed_out.status_code == 504
        api.delay = 0
        recovered = send(client, token, **kwargs)
        assert recovered.status_code == 200 and recovered.json()["progress"]["asked"] == 2
        assert len(api.decision_calls) == 1

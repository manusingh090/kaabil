import asyncio
import base64
import json
from collections.abc import Callable

import httpx
import pytest

from kaabil.core.config import load_settings
from kaabil.integrations.sarvam import SarvamClient, SarvamError
from kaabil.shared.common import Lang
from tests.wav import silent_wav, wav_seconds

Handler = Callable[[httpx.Request], httpx.Response]


def client(handler: Handler) -> SarvamClient:
    return SarvamClient(
        "test-key",
        stt_model="saaras:v4",
        translate_model="sarvam-translate:v1",
        tts_model="bulbul:v3",
        tts_speaker="shubh",
        reply_translate_model="mayura:v1",
        transport=httpx.MockTransport(handler),
    )


def test_settings_defaults_and_overrides() -> None:
    s = load_settings({})
    assert not s.sarvam.configured
    assert s.sarvam.stt_model == "saaras:v4"
    s = load_settings({"SARVAM_API_KEY": "sk_secret_123", "SARVAM_TTS_MODEL": "bulbul:v4-flash"})
    assert s.sarvam.configured
    assert s.sarvam.tts_model == "bulbul:v4-flash"
    assert "sk_secret_123" not in repr(s), "the key must never show up in logs"


def test_missing_key_is_refused() -> None:
    with pytest.raises(ValueError, match="SARVAM_API_KEY"):
        SarvamClient("", stt_model="a", translate_model="b", tts_model="c", tts_speaker="d")


def test_speech_to_text_sends_the_clip_and_language() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["key"] = request.headers["api-subscription-key"]
        seen["body"] = request.content
        return httpx.Response(200, json={"transcript": " मैं फोन ठीक करता हूँ ", "language_code": "hi-IN"})

    async def run() -> str:
        async with client(handler) as c:
            return (await c.speech_to_text(silent_wav(1), "a.wav", "hi")).text

    assert asyncio.run(run()) == "मैं फोन ठीक करता हूँ"
    assert seen["path"] == "/speech-to-text"
    assert seen["key"] == "test-key"
    body = seen["body"]
    assert isinstance(body, bytes)
    assert b"saaras:v4" in body and b"hi-IN" in body and b"transcribe" in body


def test_translate_maps_language_codes() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        sent = json.loads(request.content)
        assert sent == {
            "input": "मी रोज शेतात वडिलांना मदत करतो.",
            "source_language_code": "mr-IN",
            "target_language_code": "en-IN",
            "model": "sarvam-translate:v1",
        }
        return httpx.Response(200, json={"translated_text": "I help my father in the field every day."})

    async def run() -> str:
        async with client(handler) as c:
            return await c.translate("मी रोज शेतात वडिलांना मदत करतो.", "mr", "en")

    assert asyncio.run(run()) == "I help my father in the field every day."


def test_text_to_speech_joins_clips_into_one_wav() -> None:
    clips = [
        base64.b64encode(silent_wav(0.5, 24000)).decode(),
        base64.b64encode(silent_wav(0.25, 24000)).decode(),
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        sent = json.loads(request.content)
        assert (
            sent["language_code"] == "hi-IN" and sent["model"] == "bulbul:v3" and sent["speaker"] == "shubh"
        )
        return httpx.Response(200, json={"audios": clips})

    async def run() -> bytes:
        async with client(handler) as c:
            return await c.text_to_speech("नमस्ते", "hi")

    assert wav_seconds(asyncio.run(run())) == pytest.approx(0.75)


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (httpx.Response(401, json={"error": "invalid key"}), "401"),
        (httpx.Response(200, json={"audios": []}), "no audio"),
        (httpx.Response(200, json={"audios": ["not base64!"]}), "not valid WAV"),
    ],
)
def test_bad_answers_become_sarvam_errors(response: httpx.Response, message: str) -> None:
    async def run() -> bytes:
        async with client(lambda _: response) as c:
            return await c.text_to_speech("hello", "en")

    with pytest.raises(SarvamError, match=message):
        asyncio.run(run())


def test_network_failure_becomes_a_sarvam_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    async def run() -> str:
        async with client(handler) as c:
            return await c.translate("hello", "en", "hi")

    with pytest.raises(SarvamError, match="could not be reached") as caught:
        asyncio.run(run())
    assert caught.value.status is None


def test_long_text_is_refused_before_calling_sarvam() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("must not be called")

    async def run() -> str:
        async with client(handler) as c:
            return await c.translate("a" * 2001, "en", "hi")

    with pytest.raises(ValueError, match="2000"):
        asyncio.run(run())


@pytest.mark.parametrize(
    ("text", "source", "target", "model"),
    [
        ("What do you do on a normal day?", "en", "hi", "mayura:v1"),
        ("What do you do on a normal day?", "en", "mr", "mayura:v1"),
        ("मैं फोन ठीक करता हूँ", "hi", "en", "sarvam-translate:v1"),
        ("a" * 1001, "en", "hi", "sarvam-translate:v1"),
    ],
)
def test_replies_use_the_respectful_reply_model(text: str, source: Lang, target: Lang, model: str) -> None:
    sent: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        sent.update(json.loads(request.content))
        return httpx.Response(200, json={"translated_text": "ok"})

    async def run() -> str:
        async with client(handler) as c:
            return await c.translate(text, source, target)

    asyncio.run(run())
    assert sent["model"] == model
    expected_mode = {"hi": "formal", "mr": "classic-colloquial"}.get(target) if model == "mayura:v1" else None
    assert sent.get("mode") == expected_mode


def test_reply_model_can_be_turned_off() -> None:
    assert load_settings({}).sarvam.reply_translate_model == "mayura:v1"
    assert load_settings({"SARVAM_REPLY_TRANSLATE_MODEL": ""}).sarvam.reply_translate_model is None


def test_card_words_use_the_general_model() -> None:
    sent: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        sent.update(json.loads(request.content))
        return httpx.Response(200, json={"translated_text": "ok"})

    async def run() -> str:
        async with client(handler) as c:
            return await c.translate("electronics\ncricket", "en", "hi", words=True)

    asyncio.run(run())
    assert sent["model"] == "sarvam-translate:v1" and "mode" not in sent

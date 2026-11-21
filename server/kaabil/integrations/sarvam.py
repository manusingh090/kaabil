"""Sarvam AI client: speech to text, translation, text to speech. HTTP calls only, no logic.

Adapted from Nikunj's prototype (voice_models&profiler_agent: proto/stt.py SarvamSTT and
rig/engines.py Sarvam), rewritten as one async client.

API reference: https://docs.sarvam.ai/api-reference-docs/introduction
- POST /speech-to-text      multipart (file, model, mode, language_code); returns {"transcript", ...}
- POST /translate           JSON (input, source_language_code, target_language_code, model)
- POST /text-to-speech      JSON (text, language_code, speaker, model, ...); returns {"audios": [base64 WAV]}
"""

from __future__ import annotations

import base64
import io
import wave
from dataclasses import dataclass
from types import TracebackType
from typing import Any, Self

import httpx

from kaabil.integrations.tracing import trace_output, trace_span, trace_usage
from kaabil.shared.common import Lang

LANG_CODE: dict[Lang, str] = {"hi": "hi-IN", "mr": "mr-IN", "en": "en-IN"}

MAX_TRANSLATE_CHARS = 2000  # sarvam-translate:v1
MAX_REPLY_TRANSLATE_CHARS = 1000  # mayura:v1
# Mayura's style per language, from live checks on Kaabil's questions (2026-11-19):
# Hindi "formal" kept every meaning; "classic-colloquial" turned "you repaired" into "you got it repaired".
# Marathi "formal" turned "fix phones" into "arrange telephones"; "classic-colloquial" kept the meaning
# with everyday words ("phones fix करता").
MAYURA_MODE: dict[Lang, str] = {"hi": "formal", "mr": "classic-colloquial"}
MAX_TTS_CHARS = 2500  # bulbul REST
MAX_STT_SECONDS = 30.0  # synchronous REST call


class SarvamError(Exception):
    """Sarvam failed or could not be reached. `status` is the HTTP status, or None for network errors."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class Transcript:
    text: str
    language_code: str | None
    request_id: str | None


class SarvamClient:
    def __init__(
        self,
        api_key: str,
        *,
        stt_model: str,
        translate_model: str,
        tts_model: str,
        tts_speaker: str,
        reply_translate_model: str | None = None,
        base_url: str = "https://api.sarvam.ai",
        timeout_s: float = 30.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not api_key:
            raise ValueError("Sarvam API key is missing (set SARVAM_API_KEY)")
        self.stt_model = stt_model
        self.translate_model = translate_model
        self.reply_translate_model = reply_translate_model
        self.tts_model = tts_model
        self.tts_speaker = tts_speaker
        self._http = httpx.AsyncClient(
            base_url=base_url,
            headers={"api-subscription-key": api_key},
            timeout=timeout_s,
            transport=transport,
        )

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _post(self, path: str, **kwargs: Any) -> dict[str, Any]:
        payload = kwargs.get("json") or kwargs.get("data") or {}
        files = kwargs.get("files", {})
        inputs = {**payload}
        if "file" in files:
            inputs["audio"] = files["file"][1]  # sanitizer keeps size, never bytes or filenames
        with trace_span(
            f"sarvam.{path.strip('/')}",
            run_type="tool",
            inputs=inputs,
            metadata={"ls_provider": "sarvam", "ls_model_name": payload.get("model"), "endpoint": path},
        ) as span:
            body = await self._request(path, **kwargs)
            trace_output(span, body)
            trace_usage(span, body)
            return body

    async def _request(self, path: str, **kwargs: Any) -> dict[str, Any]:
        try:
            response = await self._http.post(path, **kwargs)
        except httpx.TimeoutException as ex:
            raise SarvamError(f"Sarvam {path} timed out") from ex
        except httpx.HTTPError as ex:
            raise SarvamError(f"Sarvam {path} could not be reached: {type(ex).__name__}") from ex
        if response.status_code >= 400:
            raise SarvamError(
                f"Sarvam {path} answered {response.status_code}",
                status=response.status_code,
            )
        body = response.json()
        if not isinstance(body, dict):
            raise SarvamError(f"Sarvam {path} returned unexpected JSON")
        return body

    async def speech_to_text(self, audio: bytes, filename: str, lang: Lang) -> Transcript:
        """Transcribe one clip (at most 30 seconds) in the student's language."""
        if not audio:
            raise ValueError("audio is empty")
        body = await self._post(
            "/speech-to-text",
            files={"file": (filename, audio)},
            data={"model": self.stt_model, "mode": "transcribe", "language_code": LANG_CODE[lang]},
        )
        return Transcript(
            text=str(body.get("transcript") or "").strip(),
            language_code=body.get("language_code"),
            request_id=body.get("request_id"),
        )

    def model_for(self, text: str, source: Lang, target: Lang, *, words: bool = False) -> str:
        """Kaabil's replies (English into Hindi or Marathi) use the reply model when one is set.

        [words] (short labels such as the Kaabil Card's "cricket", "fixing phone screens") always use
        the general model: in live tests mayura:v1 merged the lines, left English words in Marathi and
        turned "cricket" into "चढ़ाई"; labels carry no "you", so its gender-neutral form adds nothing.

        sarvam-translate:v1 picks a gender for "you" ("करती हैं" / "करते हैं") and mixes in the informal
        "तुम" / "तू"; mayura:v1 keeps the respectful, gender-neutral "आप" / "तुम्ही" form that suits any
        student. mayura:v1 takes at most 1,000 characters, so longer text uses the general model.
        """
        if (
            not words
            and self.reply_translate_model
            and source == "en"
            and target != "en"
            and len(text) <= MAX_REPLY_TRANSLATE_CHARS
        ):
            return self.reply_translate_model
        return self.translate_model

    async def translate(self, text: str, source: Lang, target: Lang, *, words: bool = False) -> str:
        if not text.strip():
            raise ValueError("text is empty")
        if len(text) > MAX_TRANSLATE_CHARS:
            raise ValueError(f"text is longer than {MAX_TRANSLATE_CHARS} characters")
        model = self.model_for(text, source, target, words=words)
        body = await self._post(
            "/translate",
            json={
                "input": text,
                "source_language_code": LANG_CODE[source],
                "target_language_code": LANG_CODE[target],
                "model": model,
                **(
                    {"mode": MAYURA_MODE[target]}
                    if model.startswith("mayura") and target in MAYURA_MODE
                    else {}
                ),
            },
        )
        translated = body.get("translated_text")
        if not isinstance(translated, str):
            raise SarvamError("Sarvam /translate returned no translated_text")
        return translated

    async def text_to_speech(self, text: str, lang: Lang, pace: float = 1.0) -> bytes:
        """Speak `text` in `lang`. Returns WAV bytes."""
        if not text.strip():
            raise ValueError("text is empty")
        if len(text) > MAX_TTS_CHARS:
            raise ValueError(f"text is longer than {MAX_TTS_CHARS} characters")
        body = await self._post(
            "/text-to-speech",
            json={
                "text": text,
                "language_code": LANG_CODE[lang],
                "speaker": self.tts_speaker,
                "model": self.tts_model,
                "pace": min(2.0, max(0.5, pace)),
            },
        )
        audios = body.get("audios")
        if not isinstance(audios, list) or not audios:
            raise SarvamError("Sarvam /text-to-speech returned no audio")
        try:
            clips = [base64.b64decode(a, validate=True) for a in audios]
            return clips[0] if len(clips) == 1 else join_wavs(clips)
        except (TypeError, ValueError, wave.Error, EOFError) as ex:
            raise SarvamError("Sarvam /text-to-speech returned audio that is not valid WAV") from ex


def join_wavs(clips: list[bytes]) -> bytes:
    """Join WAV clips that share one format into a single WAV file."""
    out = io.BytesIO()
    params = None
    with wave.open(out, "wb") as writer:
        for clip in clips:
            with wave.open(io.BytesIO(clip), "rb") as reader:
                p = (reader.getnchannels(), reader.getsampwidth(), reader.getframerate())
                if params is None:
                    params = p
                    writer.setnchannels(p[0])
                    writer.setsampwidth(p[1])
                    writer.setframerate(p[2])
                elif p != params:
                    raise wave.Error("audio clips have different formats")
                writer.writeframes(reader.readframes(reader.getnframes()))
    return out.getvalue()

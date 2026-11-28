"""Voice for the chat turn: hear what the student said, and say the reply back.

    heard = await voice.hear(audio, "answer.wav", "hi")   # Hindi text + simple English for the agents
    spoken = await voice.say(reply_en, "hi")               # Hindi text + WAV audio for the app

Agents only ever see simple English (docs/KAABIL.md section 3); translation happens here, at the
edges. English speakers skip translation.
"""

from __future__ import annotations

import io
import wave
from dataclasses import dataclass, field
from typing import Protocol

from kaabil.core.config import Settings
from kaabil.integrations.sarvam import MAX_STT_SECONDS, SarvamClient, Transcript
from kaabil.services.glossary import LockedTerm, lock, unlock
from kaabil.services.numwords import speakable
from kaabil.shared.common import Lang


class SpeechApi(Protocol):
    """What the service needs from Sarvam; tests pass a fake."""

    async def speech_to_text(self, audio: bytes, filename: str, lang: Lang) -> Transcript: ...

    async def translate(self, text: str, source: Lang, target: Lang, *, words: bool = False) -> str: ...

    async def text_to_speech(self, text: str, lang: Lang, pace: float = 1.0) -> bytes: ...

    async def aclose(self) -> None: ...


class AudioTooLong(ValueError):
    """The clip is longer than one speech-to-text call accepts; the app should record at most 30 s."""


@dataclass(frozen=True)
class Heard:
    text: str  # in the student's language
    text_en: str  # simple English, for the agents
    lang: Lang

    @property
    def clear(self) -> bool:
        """False when nothing was heard; the agent asks again."""
        return bool(self.text_en.strip())


@dataclass(frozen=True)
class Spoken:
    text: str  # the reply in the student's language
    audio_wav: bytes
    lost_terms: list[LockedTerm] = field(default_factory=list)  # names the translator dropped


def wav_seconds(audio: bytes) -> float | None:
    """Length of a WAV clip, or None when the audio is not WAV (other formats are not checked)."""
    try:
        with wave.open(io.BytesIO(audio), "rb") as reader:
            return reader.getnframes() / reader.getframerate()
    except (wave.Error, EOFError):
        return None


class VoiceService:
    def __init__(self, speech: SpeechApi) -> None:
        self._speech = speech

    async def aclose(self) -> None:
        """Close the connections to Sarvam; call once when the app shuts down."""
        await self._speech.aclose()

    async def translate_text(self, text: str, source: Lang, target: Lang) -> str:
        return text if source == target else await self._speech.translate(text, source, target)

    async def translate_words(self, text: str, source: Lang, target: Lang) -> str:
        """Short labels, one per line (the Kaabil Card): the general model, which keeps the lines."""
        return text if source == target else await self._speech.translate(text, source, target, words=True)

    async def transcribe(self, audio: bytes, filename: str, lang: Lang) -> str:
        seconds = wav_seconds(audio)
        if seconds is not None and seconds > MAX_STT_SECONDS:
            raise AudioTooLong(f"clip is {seconds:.0f} s; at most {MAX_STT_SECONDS:.0f} s per answer")
        return (await self._speech.speech_to_text(audio, filename, lang)).text

    async def hear(self, audio: bytes, filename: str, lang: Lang) -> Heard:
        text = await self.transcribe(audio, filename, lang)
        if not text or lang == "en":
            return Heard(text=text, text_en=text, lang=lang)
        return Heard(text=text, text_en=await self._speech.translate(text, lang, "en"), lang=lang)

    async def say(self, text_en: str, lang: Lang, names: dict[str, str] | None = None) -> Spoken:
        """Translate the agent's English reply and speak it.

        `names` maps names that must not be translated (scheme names) to the name to use in `lang`.
        """
        lost: list[LockedTerm] = []
        if lang == "en":
            text = text_en
        else:
            locked_text, terms = lock(text_en, names or {})
            translated = await self._speech.translate(locked_text, "en", lang)
            text, lost = unlock(translated, terms)
        audio = await self._speech.text_to_speech(speakable(text, lang), lang)
        return Spoken(text=text, audio_wav=audio, lost_terms=lost)


def build_voice_service(settings: Settings) -> VoiceService | None:
    """The voice service backed by Sarvam, or None when SARVAM_API_KEY is not set."""
    s = settings.sarvam
    if not s.api_key:
        return None
    client = SarvamClient(
        s.api_key,
        stt_model=s.stt_model,
        translate_model=s.translate_model,
        reply_translate_model=s.reply_translate_model,
        tts_model=s.tts_model,
        tts_speaker=s.tts_speaker,
        base_url=s.base_url,
        timeout_s=s.timeout_s,
    )
    return VoiceService(client)

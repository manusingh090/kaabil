"""The internal voice service (GPU): speech to text, translation, text to speech.

DRAFT CONTRACT. The voice service is built by the voice members; this is only what the backend
sends it and expects back. Owners may change it; keep the backend's voice client in step.

Only the main backend calls it; the app never does. Agents only see the English side.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from kaabil.schemas.common import Lang, Model


class SttOut(Model):
    """POST /stt (multipart `audio` + `lang`). IndicConformer for hi/mr, Whisper for en."""

    text: str
    lang: Lang
    model: str = Field(examples=["indicconformer-600m-multilingual"])
    duration_s: float = Field(ge=0)
    clear: bool = Field(description="False when too little speech was heard; the agent asks again")


class LockedTerm(Model):
    """Glossary lock: replaced by a placeholder before translation, restored after."""

    placeholder: str = Field(pattern=r"^__T\d+__$", examples=["__T1__"])
    source: str = Field(examples=["Central Sector Scheme of Scholarship"])
    target: str = Field(description="The chosen name in the target language")


class TranslateIn(Model):
    """POST /translate. Skipped when source and target are both English."""

    text: str = Field(min_length=1, max_length=4000)
    source: Lang
    target: Lang
    locked_terms: list[LockedTerm] = Field(default_factory=list)


class TranslateOut(Model):
    text: str
    model: str = Field(examples=["indictrans2-dist-200m"])


class TtsIn(Model):
    """POST /tts. Indic-TTS for hi/mr, Parler-TTS for en."""

    text: str = Field(min_length=1, max_length=1000)
    lang: Lang
    voice: Literal["female", "male"] = "female"


class TtsOut(Model):
    audio_key: str = Field(description="Storage key of the generated audio")
    duration_s: float = Field(ge=0)

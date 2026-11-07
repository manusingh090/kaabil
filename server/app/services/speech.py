"""Speech orchestration: ASR with fallback chain, TTS, translation."""
from __future__ import annotations

from typing import Protocol

SUPPORTED_LANGS = {"hi", "mr", "en", "ta", "bn"}


class SpeechUnavailable(RuntimeError):
    pass


class AsrProvider(Protocol):
    name: str
    configured: bool

    def transcribe(self, audio: bytes, filename: str, lang: str) -> str: ...


def transcribe(chain: list[AsrProvider], audio: bytes, filename: str, lang: str) -> tuple[str, str]:
    """Try each configured provider in order. Returns (text, provider_name)."""
    errors = []
    for provider in chain:
        if not getattr(provider, "configured", True):
            errors.append(f"{provider.name}: not configured")
            continue
        try:
            return provider.transcribe(audio, filename, lang).strip(), provider.name
        except Exception as exc:  # noqa: BLE001 - any provider failure moves to the next one
            errors.append(f"{provider.name}: {exc}")
    raise SpeechUnavailable("; ".join(errors) or "no ASR provider configured")

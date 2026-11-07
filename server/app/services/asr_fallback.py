"""Groq-hosted Whisper ASR (OpenAI-compatible), the fallback when BHASHINI fails."""
from __future__ import annotations

import httpx

GROQ_TRANSCRIBE_URL = "https://api.groq.com/openai/v1/audio/transcriptions"


class WhisperError(RuntimeError):
    pass


class WhisperAsr:
    name = "whisper"

    def __init__(self, api_key: str, model: str, timeout: float = 60.0) -> None:
        self._api_key = api_key
        self._model = model
        self._timeout = timeout

    @property
    def configured(self) -> bool:
        return bool(self._api_key and self._model)

    def transcribe(self, audio: bytes, filename: str, lang: str) -> str:
        if not self.configured:
            raise WhisperError("Whisper fallback is not configured (GROQ_API_KEY)")
        try:
            response = httpx.post(
                GROQ_TRANSCRIBE_URL,
                headers={"Authorization": f"Bearer {self._api_key}"},
                files={"file": (filename or "audio.wav", audio)},
                data={"model": self._model, "language": lang, "response_format": "json"},
                timeout=self._timeout,
            )
            response.raise_for_status()
            return response.json()["text"]
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            raise WhisperError(f"Whisper transcription failed: {exc}") from exc

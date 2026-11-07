"""Speech-to-text inside our server with faster-whisper (ASR_PROVIDER=local, docs/ai_voice_plan.md).

Optional dependency: pip install -e "server[asr]". The model loads lazily on the first request and is reused.
"""
from __future__ import annotations

import importlib.util
import io
import threading


class LocalWhisperError(RuntimeError):
    pass


class LocalWhisperAsr:
    name = "local"

    def __init__(self, model: str, device: str) -> None:
        self._model_name = model
        self._device = device
        self._model = None
        self._lock = threading.Lock()

    @property
    def configured(self) -> bool:
        return importlib.util.find_spec("faster_whisper") is not None

    def _load(self):
        with self._lock:
            if self._model is None:
                from faster_whisper import WhisperModel  # optional dependency

                compute_type = "float16" if self._device == "cuda" else "int8"
                self._model = WhisperModel(self._model_name, device=self._device, compute_type=compute_type)
        return self._model

    def transcribe(self, audio: bytes, filename: str, lang: str) -> str:
        if not self.configured:
            raise LocalWhisperError('faster-whisper is not installed (pip install -e "server[asr]")')
        try:
            segments, _info = self._load().transcribe(io.BytesIO(audio), language=lang, vad_filter=True)
            return " ".join(segment.text.strip() for segment in segments).strip()
        except Exception as exc:  # noqa: BLE001 - decoding/model errors move to the next provider
            raise LocalWhisperError(f"local Whisper failed: {exc}") from exc

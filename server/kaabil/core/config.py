"""Settings read from the environment.

Put secrets in `server/.env` (git-ignored) and run with `uv run --env-file .env ...`.
`server/.env.example` lists every setting.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class SarvamSettings:
    api_key: str | None = field(default=None, repr=False)
    base_url: str = "https://api.sarvam.ai"
    stt_model: str = "saaras:v4"
    translate_model: str = "sarvam-translate:v1"
    tts_model: str = "bulbul:v3"
    tts_speaker: str = "shubh"
    timeout_s: float = 30.0

    @property
    def configured(self) -> bool:
        return bool(self.api_key)


@dataclass(frozen=True)
class Settings:
    sarvam: SarvamSettings


def load_settings(env: dict[str, str] | None = None) -> Settings:
    """Build settings from environment variables; anything unset keeps its default."""
    e = os.environ if env is None else env
    d = SarvamSettings()
    sarvam = SarvamSettings(
        api_key=e.get("SARVAM_API_KEY") or None,
        base_url=e.get("SARVAM_BASE_URL", d.base_url),
        stt_model=e.get("SARVAM_STT_MODEL", d.stt_model),
        translate_model=e.get("SARVAM_TRANSLATE_MODEL", d.translate_model),
        tts_model=e.get("SARVAM_TTS_MODEL", d.tts_model),
        tts_speaker=e.get("SARVAM_TTS_SPEAKER", d.tts_speaker),
        timeout_s=float(e.get("SARVAM_TIMEOUT_S", d.timeout_s)),
    )
    return Settings(sarvam=sarvam)

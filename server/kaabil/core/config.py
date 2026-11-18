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


DEV_JWT_SECRET = "dev-only-jwt-secret-change-me-before-any-real-use"
DEV_PHONE_SALT = "dev-only-salt"


@dataclass(frozen=True)
class Settings:
    sarvam: SarvamSettings = field(default_factory=SarvamSettings)
    env: str = "dev"  # dev | test | prod
    mongo_url: str = "mongodb://localhost:27017"
    mongo_db: str = "kaabil"
    jwt_secret: str = field(default=DEV_JWT_SECRET, repr=False)
    token_hours: int = 72
    phone_salt: str = field(default=DEV_PHONE_SALT, repr=False)
    dev_otp: str | None = field(default="1234", repr=False)
    """Fixed login code for prototyping. Set DEV_OTP to empty to turn it off; refused in prod."""

    def check(self) -> None:
        """Refuse to run in production with development secrets or the fixed login code."""
        if self.env != "prod":
            return
        problems = []
        if self.jwt_secret == DEV_JWT_SECRET or len(self.jwt_secret) < 32:
            problems.append("JWT_SECRET (at least 32 characters)")
        if self.phone_salt == DEV_PHONE_SALT:
            problems.append("PHONE_SALT")
        if self.dev_otp:
            problems.append("DEV_OTP (must be empty)")
        if problems:
            raise RuntimeError("ENV=prod needs real values for: " + ", ".join(problems))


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
    d2 = Settings()
    settings = Settings(
        sarvam=sarvam,
        env=e.get("ENV", d2.env),
        mongo_url=e.get("MONGO_URL", d2.mongo_url),
        mongo_db=e.get("MONGO_DB", d2.mongo_db),
        jwt_secret=e.get("JWT_SECRET", d2.jwt_secret),
        token_hours=int(e.get("TOKEN_HOURS", d2.token_hours)),
        phone_salt=e.get("PHONE_SALT", d2.phone_salt),
        dev_otp=e.get("DEV_OTP", d2.dev_otp) or None,
    )
    settings.check()
    return settings

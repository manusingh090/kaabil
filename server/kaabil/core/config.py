"""Settings read from the environment.

Put secrets in `server/.env` (git-ignored) and run with `uv run --env-file .env ...`.
`server/.env.example` lists every setting.
"""

from __future__ import annotations

import base64
import binascii
import os
from dataclasses import dataclass, field
from typing import Literal


@dataclass(frozen=True)
class SarvamSettings:
    api_key: str | None = field(default=None, repr=False)
    base_url: str = "https://api.sarvam.ai"
    stt_model: str = "saaras:v4"
    translate_model: str = "sarvam-translate:v1"
    reply_translate_model: str | None = "mayura:v1"
    """Model for Kaabil's replies into Hindi or Marathi: respectful, gender-neutral "you".
    Set SARVAM_REPLY_TRANSLATE_MODEL empty to use translate_model for everything."""
    tts_model: str = "bulbul:v3"
    tts_speaker: str = "shubh"
    timeout_s: float = 30.0

    @property
    def configured(self) -> bool:
        return bool(self.api_key)


@dataclass(frozen=True)
class OpenRouterSettings:
    api_key: str | None = field(default=None, repr=False)
    base_url: str = "https://openrouter.ai"
    decider_model: str = "~perplexity/pplx-decider-flash-latest"
    profile_model: str = "nvidia/nemotron-3.5-super-vl"
    fallback_model: str | None = "qwen/qwen3-30b-a3b-instruct-2507"
    career_model: str | None = None
    """Plan my path's model; None uses profile_model. The fallback model is shared."""
    vision_model: str | None = "qwen/qwen2.5-vl-72b-instruct"
    """Proof Checker's model for mission photos; the profile model (a vision model) is its fallback."""
    career_max_tokens: int = 4500
    """Upper limit for each Plan my path call (the choice, and each card's explanation)."""
    timeout_s: float = 30.0
    max_retries: int = 1

    @property
    def configured(self) -> bool:
        return bool(self.api_key)


@dataclass(frozen=True)
class EmbeddingSettings:
    """An OpenAI-compatible `/embeddings` endpoint serving BGE-M3. No URL or no key: embeddings are off."""

    api_url: str | None = "https://openrouter.ai/api/v1"
    api_key: str | None = field(default=None, repr=False)
    """EMBEDDING_API_KEY, or OPENROUTER_API_KEY when that is unset."""
    model: str = "baai/bge-m3"
    dim: int = 1024
    batch_size: int = 32
    timeout_s: float = 30.0

    @property
    def configured(self) -> bool:
        return bool(self.api_url and self.api_key)


def check_file_key(value: str) -> None:
    """FILE_ENCRYPTION_KEY must be 32 bytes in URL-safe base64."""
    try:
        key = base64.urlsafe_b64decode(value.strip().encode())
    except (binascii.Error, ValueError) as ex:
        raise ValueError("FILE_ENCRYPTION_KEY is not URL-safe base64") from ex
    if len(key) != 32:
        raise ValueError("FILE_ENCRYPTION_KEY must be 32 bytes (44 base64 characters)")


@dataclass(frozen=True)
class FcmSettings:
    """Firebase Cloud Messaging (push). Both values set turn push on; otherwise push is skipped."""

    project_id: str | None = None
    service_account_file: str | None = None
    """Path to the Firebase service-account JSON key (keep it out of git, like .env)."""
    timeout_s: float = 10.0

    @property
    def configured(self) -> bool:
        return bool(self.project_id and self.service_account_file)


@dataclass(frozen=True)
class WhatsAppSettings:
    """Meta WhatsApp Business Cloud API. Sending needs the token and phone number id; the webhook
    needs the app secret (signature check) and the verify token (Meta's handshake). Unset = off."""

    token: str | None = field(default=None, repr=False)
    phone_number_id: str | None = None
    app_secret: str | None = field(default=None, repr=False)
    verify_token: str | None = field(default=None, repr=False)
    api_version: str = "v23.0"
    base_url: str = "https://graph.facebook.com"
    timeout_s: float = 15.0

    @property
    def can_send(self) -> bool:
        return bool(self.token and self.phone_number_id)

    @property
    def can_receive(self) -> bool:
        return bool(self.app_secret)


DEV_JWT_SECRET = "dev-only-jwt-secret-change-me-before-any-real-use"
DEV_PHONE_SALT = "dev-only-salt"


@dataclass(frozen=True)
class Settings:
    sarvam: SarvamSettings = field(default_factory=SarvamSettings)
    openrouter: OpenRouterSettings = field(default_factory=OpenRouterSettings)
    embeddings: EmbeddingSettings = field(default_factory=EmbeddingSettings)
    fcm: FcmSettings = field(default_factory=FcmSettings)
    whatsapp: WhatsAppSettings = field(default_factory=WhatsAppSettings)
    graph_checkpointer: Literal["mongo", "memory"] = "mongo"
    chat_timeout_s: float = 120.0
    env: str = "dev"  # dev | test | prod
    mongo_url: str = "mongodb://localhost:27017/?directConnection=true"
    mongo_db: str = "kaabil"
    jwt_secret: str = field(default=DEV_JWT_SECRET, repr=False)
    token_hours: int = 72
    phone_salt: str = field(default=DEV_PHONE_SALT, repr=False)
    cors_origins: tuple[str, ...] = ()
    """Extra browser origins allowed to call the API (comma-separated CORS_ORIGINS). Outside prod,
    any http://localhost or 127.0.0.1 port is also allowed, for the Flutter web app in Chrome."""
    file_encryption_key: str | None = field(default=None, repr=False)
    """32 random bytes, URL-safe base64, that encrypt stored files. Required in prod; without it, storing
    or reading files fails with a clear error. Make one with
    `uv run python -c "from kaabil.integrations.storage import generate_key; print(generate_key())"`.
    Never change it once files exist: they could no longer be read."""
    dev_otp: str | None = field(default="1234", repr=False)
    """Fixed login code for prototyping. Set DEV_OTP to empty to turn it off; refused in prod."""

    def check(self) -> None:
        """Refuse to run in production with development secrets or the fixed login code."""
        if self.graph_checkpointer not in {"mongo", "memory"}:
            raise ValueError("GRAPH_CHECKPOINTER must be mongo or memory")
        if self.chat_timeout_s <= 0 or self.openrouter.timeout_s <= 0:
            raise ValueError("Chat and OpenRouter timeouts must be positive")
        if self.fcm.timeout_s <= 0:
            raise ValueError("FCM_TIMEOUT_S must be positive")
        if not 0 <= self.openrouter.max_retries <= 2:
            raise ValueError("OPENROUTER_MAX_RETRIES must be between 0 and 2")
        if self.embeddings.dim != 1024:
            raise ValueError("EMBEDDING_DIM must be 1024 (BGE-M3; the vector indexes use 1024)")
        if not 1 <= self.embeddings.batch_size <= 256:
            raise ValueError("EMBEDDING_BATCH_SIZE must be between 1 and 256")
        if self.file_encryption_key is not None:
            check_file_key(self.file_encryption_key)
        if self.whatsapp.timeout_s <= 0:
            raise ValueError("WHATSAPP_TIMEOUT_S must be positive")
        if self.env != "prod":
            return
        problems = []
        if self.jwt_secret == DEV_JWT_SECRET or len(self.jwt_secret) < 32:
            problems.append("JWT_SECRET (at least 32 characters)")
        if self.phone_salt == DEV_PHONE_SALT:
            problems.append("PHONE_SALT")
        if self.dev_otp:
            problems.append("DEV_OTP (must be empty)")
        if self.graph_checkpointer != "mongo":
            problems.append("GRAPH_CHECKPOINTER (must be mongo)")
        if not self.file_encryption_key:
            problems.append("FILE_ENCRYPTION_KEY")
        if self.whatsapp.can_send and not self.whatsapp.can_receive:
            problems.append("WHATSAPP_APP_SECRET (needed with WHATSAPP_TOKEN, to check the webhook)")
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
        reply_translate_model=e.get("SARVAM_REPLY_TRANSLATE_MODEL", d.reply_translate_model) or None,
        tts_model=e.get("SARVAM_TTS_MODEL", d.tts_model),
        tts_speaker=e.get("SARVAM_TTS_SPEAKER", d.tts_speaker),
        timeout_s=float(e.get("SARVAM_TIMEOUT_S", d.timeout_s)),
    )
    ed = EmbeddingSettings()
    embeddings = EmbeddingSettings(
        api_url=e.get("EMBEDDING_API_URL", ed.api_url) or None,
        api_key=e.get("EMBEDDING_API_KEY") or e.get("OPENROUTER_API_KEY") or None,
        model=e.get("EMBEDDING_MODEL", ed.model),
        dim=int(e.get("EMBEDDING_DIM", ed.dim)),
        batch_size=int(e.get("EMBEDDING_BATCH_SIZE", ed.batch_size)),
        timeout_s=float(e.get("EMBEDDING_TIMEOUT_S", ed.timeout_s)),
    )
    wd = WhatsAppSettings()
    whatsapp = WhatsAppSettings(
        token=e.get("WHATSAPP_TOKEN") or None,
        phone_number_id=e.get("WHATSAPP_PHONE_NUMBER_ID") or None,
        app_secret=e.get("WHATSAPP_APP_SECRET") or None,
        verify_token=e.get("WHATSAPP_VERIFY_TOKEN") or None,
        api_version=e.get("WHATSAPP_API_VERSION") or wd.api_version,
        base_url=e.get("WHATSAPP_BASE_URL") or wd.base_url,
        timeout_s=float(e.get("WHATSAPP_TIMEOUT_S", wd.timeout_s)),
    )
    d2 = Settings()
    od = OpenRouterSettings()
    checkpointer = e.get("GRAPH_CHECKPOINTER", d2.graph_checkpointer)
    if checkpointer not in {"mongo", "memory"}:
        raise ValueError("GRAPH_CHECKPOINTER must be mongo or memory")
    settings = Settings(
        sarvam=sarvam,
        openrouter=OpenRouterSettings(
            api_key=e.get("OPENROUTER_API_KEY") or None,
            base_url=e.get("OPENROUTER_BASE_URL", od.base_url),
            decider_model=e.get("OPENROUTER_DECIDER_MODEL", od.decider_model),
            profile_model=e.get("OPENROUTER_PROFILE_MODEL", od.profile_model),
            fallback_model=e.get("OPENROUTER_FALLBACK_MODEL", od.fallback_model) or None,
            career_model=e.get("OPENROUTER_CAREER_MODEL") or None,
            vision_model=e.get("OPENROUTER_VISION_MODEL", od.vision_model) or None,
            career_max_tokens=int(e.get("OPENROUTER_CAREER_MAX_TOKENS", od.career_max_tokens)),
            timeout_s=float(e.get("OPENROUTER_TIMEOUT_S", od.timeout_s)),
            max_retries=int(e.get("OPENROUTER_MAX_RETRIES", od.max_retries)),
        ),
        embeddings=embeddings,
        fcm=FcmSettings(
            project_id=e.get("FCM_PROJECT_ID") or None,
            service_account_file=e.get("FCM_SERVICE_ACCOUNT_FILE") or None,
            timeout_s=float(e.get("FCM_TIMEOUT_S", FcmSettings().timeout_s)),
        ),
        whatsapp=whatsapp,
        graph_checkpointer="mongo" if checkpointer == "mongo" else "memory",
        chat_timeout_s=float(e.get("CHAT_TIMEOUT_S", d2.chat_timeout_s)),
        env=e.get("ENV", d2.env),
        mongo_url=e.get("MONGO_URL", d2.mongo_url),
        mongo_db=e.get("MONGO_DB", d2.mongo_db),
        jwt_secret=e.get("JWT_SECRET", d2.jwt_secret),
        token_hours=int(e.get("TOKEN_HOURS", d2.token_hours)),
        phone_salt=e.get("PHONE_SALT", d2.phone_salt),
        cors_origins=tuple(o.strip() for o in e.get("CORS_ORIGINS", "").split(",") if o.strip()),
        dev_otp=e.get("DEV_OTP", d2.dev_otp) or None,
        file_encryption_key=e.get("FILE_ENCRYPTION_KEY") or None,
    )
    settings.check()
    return settings

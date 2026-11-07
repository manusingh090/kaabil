"""Settings come from environment variables and infra/.env (see infra/.env.example)."""
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
_DEV_JWT_SECRET = "dev-insecure-jwt-secret-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / "infra" / ".env", extra="ignore")

    env: Literal["dev", "test", "prod"] = "dev"
    public_base_url: str = "http://localhost:8000"
    cors_origins: list[str] = ["*"]
    auto_create_tables: bool = True

    # Database
    database_url: str = "sqlite:///./kaabil-dev.db"

    # Auth and secrets
    jwt_secret: str = _DEV_JWT_SECRET
    jwt_ttl_hours: int = 72
    phone_hash_salt: str = "dev-phone-salt"
    field_encryption_key: str = ""  # Fernet key; derived from jwt_secret when empty (dev only)
    auth_provider: Literal["dev", "supabase"] = "dev"
    dev_otp_code: str = "123456"
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""

    # Speech-to-text (docs/ai_voice_plan.md): the chosen provider first, the others as backups when configured
    asr_provider: Literal["local", "groq", "bhashini"] = "local"
    asr_model: str = "large-v3-turbo"  # faster-whisper model for ASR_PROVIDER=local
    asr_device: Literal["auto", "cuda", "cpu"] = "auto"
    asr_fallback_model: str = "whisper-large-v3"  # Groq Whisper model

    # AI (swappable): fake = built-in deterministic fallbacks; local = Ollama/vLLM (OpenAI-compatible); groq = cloud
    llm_provider: Literal["fake", "local", "groq"] = "fake"
    llm_base_url: str = ""
    llm_model: str = ""
    groq_api_key: str = ""
    bhashini_user_id: str = ""
    bhashini_api_key: str = ""
    bhashini_pipeline_id: str = "64392f96daac500b55c543cd"
    embedding_provider: Literal["hash", "bge-m3"] = "hash"
    embedding_model: str = "BAAI/bge-m3"

    # Storage
    storage_provider: Literal["local", "supabase"] = "local"
    storage_dir: Path = REPO_ROOT / "server" / ".storage"
    storage_bucket: str = "kaabil"

    # Payments (test mode only)
    payment_provider: Literal["mock", "razorpay"] = "mock"
    payout_provider: Literal["mock", "razorpayx"] = "mock"
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = "dev-webhook-secret"

    # Messaging
    whatsapp_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_verify_token: str = "dev-verify-token"
    whatsapp_app_secret: str = ""
    whatsapp_graph_version: str = "v21.0"
    sms_provider: Literal["console", "exotel", "twilio"] = "console"
    sms_account_sid: str = ""
    sms_auth_token: str = ""
    sms_from: str = ""

    # Credentials
    vc_signing_key_b64: str = ""  # base64 of a 32-byte Ed25519 seed; derived from jwt_secret when empty (dev only)
    vc_issuer: str = "did:web:kaabil.example"

    # Data
    data_dir: Path = REPO_ROOT / "data"

    @model_validator(mode="after")
    def _prod_requires_real_secrets(self) -> "Settings":
        if self.env == "prod":
            missing = [
                name
                for name, bad in (
                    ("JWT_SECRET", self.jwt_secret == _DEV_JWT_SECRET),
                    ("PHONE_HASH_SALT", self.phone_hash_salt == "dev-phone-salt"),
                    ("FIELD_ENCRYPTION_KEY", not self.field_encryption_key),
                    ("VC_SIGNING_KEY_B64", not self.vc_signing_key_b64),
                    ("WHATSAPP_APP_SECRET", bool(self.whatsapp_token) and not self.whatsapp_app_secret),
                )
                if bad
            ]
            if missing:
                raise ValueError(f"ENV=prod requires real values for: {', '.join(missing)}")
        if self.llm_provider == "groq" and not (self.groq_api_key and self.llm_model):
            raise ValueError("LLM_PROVIDER=groq requires GROQ_API_KEY and LLM_MODEL")
        if self.llm_provider == "local" and not (self.llm_base_url and self.llm_model):
            raise ValueError("LLM_PROVIDER=local requires LLM_BASE_URL (e.g. http://localhost:11434/v1) and LLM_MODEL")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()

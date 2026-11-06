from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All configuration comes from infra/.env (see infra/.env.example)."""

    model_config = SettingsConfigDict(env_file="../infra/.env", extra="ignore")

    supabase_url: str = ""
    database_url: str = ""
    groq_api_key: str = ""
    llm_model: str = ""
    payout_provider: str = "mock"


settings = Settings()

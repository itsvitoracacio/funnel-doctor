from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Literal["local", "dev", "prod"] = "local"
    database_url: str = ""
    git_sha: str = "unknown"  # Vercel sets VERCEL_GIT_COMMIT_SHA; see health router

    agent_mode: Literal["stub", "live", "cache_only"] = "stub"
    openai_api_key: str = ""
    openai_model: str = "gpt-4.1-mini"

    detection_mode: Literal["seeded", "learning"] = "seeded"  # SPEC 12

    delivery_mode: Literal["dry_run", "live"] = "dry_run"
    slack_bot_token: str = ""
    slack_alert_channel: str = "#funnel-doctor-alerts"
    resend_api_key: str = ""
    alert_email_from: str = "Funnel Doctor <onboarding@resend.dev>"
    alert_email_to: str = ""

    web_origins: str = "http://localhost:3000"


@lru_cache
def get_settings() -> Settings:
    return Settings()

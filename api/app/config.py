"""Runtime settings, read from environment variables (see .env.example)."""

from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Self

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET_KEY = "change-me-in-dev-only"  # noqa: S105 public default, refused in production


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    database_url: str = "postgresql+psycopg://pb:pb@localhost:5432/prontobadante"
    secret_key: SecretStr = SecretStr(DEV_SECRET_KEY)
    web_base_url: str = "http://localhost:3000"

    # LLM gateway (OpenAI-compatible). Changing model = changing this string.
    llm_base_url: str = "https://openrouter.ai/api/v1"
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = "meta/muse-ember-1.1"  # ADR 0006
    llm_timeout_s: float = 60.0
    llm_mode: str = "replay"  # live | replay (recorded responses, used in CI) | record
    llm_recordings_dir: str = str(Path(__file__).resolve().parents[1] / "tests" / "llm_recordings")
    llm_max_output_retries: int = 2  # re-asks after invalid JSON (3 attempts in total)
    llm_max_transport_retries: int = 3  # backoff on network errors, 429 and 5xx
    # Date the matching treats as today (ages, valid qualifications). Prompts depend on it, so
    # replayed recordings only match the date they were recorded on. Ignored with LLM_MODE=live.
    matching_today: date | None = None

    smtp_host: str = "localhost"
    smtp_port: int = 1025
    mail_from: str = "prontoBadante <noreply@prontobadante.local>"

    @model_validator(mode="after")
    def _real_secret_in_production(self) -> Self:
        """Sessions and family links are signed with this key: the public default forges both."""
        if self.app_env == "production" and self.secret_key.get_secret_value() in (
            "",
            DEV_SECRET_KEY,
        ):
            raise ValueError("SECRET_KEY must be set to a private value when APP_ENV=production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()

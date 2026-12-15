"""Runtime settings, read from environment variables (see .env.example)."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    database_url: str = "postgresql+psycopg://pb:pb@localhost:5432/prontobadante"
    secret_key: SecretStr = SecretStr("change-me-in-dev-only")
    web_base_url: str = "http://localhost:3000"

    # LLM gateway (OpenAI-compatible). Changing model = changing this string.
    llm_base_url: str = "https://openrouter.ai/api/v1"
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = "meta/muse-ember-1.1:free"
    llm_timeout_s: float = 60.0
    llm_mode: str = "replay"  # live | replay (recorded responses, used in CI) | record
    llm_recordings_dir: str = str(Path(__file__).resolve().parents[1] / "tests" / "llm_recordings")
    llm_max_output_retries: int = 2  # re-asks after invalid JSON (3 attempts in total)
    llm_max_transport_retries: int = 3  # backoff on network errors, 429 and 5xx

    smtp_host: str = "localhost"
    smtp_port: int = 1025
    mail_from: str = "prontoBadante <noreply@prontobadante.local>"


@lru_cache
def get_settings() -> Settings:
    return Settings()

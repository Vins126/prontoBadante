"""Runtime settings, read from environment variables (see .env.example)."""

from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

API_DIR = Path(__file__).resolve().parents[1]
DEV_SECRET_KEY = "change-me-in-dev-only"  # noqa: S105 public default, refused in production


class Settings(BaseSettings):
    # Absolute paths: the same settings load from any working directory. api/.env wins.
    model_config = SettingsConfigDict(
        env_file=(API_DIR.parent / ".env", API_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    database_url: str = "postgresql+psycopg://pb:pb@localhost:5432/prontobadante"
    secret_key: SecretStr = SecretStr(DEV_SECRET_KEY)
    web_base_url: str = "http://localhost:3000"

    # LLM gateway (OpenAI-compatible). Changing model = changing this string.
    llm_base_url: str = "https://openrouter.ai/api/v1"
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = "meta/muse-ember-1.1"  # ADR 0006
    llm_timeout_s: float = 60.0
    # live | replay (recorded responses, used in CI) | demo (recorded, else by rules) | record
    llm_mode: str = "replay"
    llm_recordings_dir: str = str(API_DIR / "tests" / "llm_recordings")
    llm_max_output_retries: int = 2  # re-asks after invalid JSON (3 attempts in total)
    llm_max_transport_retries: int = 3  # backoff on network errors, 429 and 5xx
    # Date the matching treats as today (ages, valid qualifications). Prompts depend on it, so
    # replayed recordings only match the date they were recorded on. Ignored with LLM_MODE=live.
    matching_today: date | None = None

    # A model trained by app/matching/learning.py: its ranking goes to the worker's log and nowhere
    # else (ADR 0009). Empty: off.
    shadow_model: str = ""

    # Our Photon server for street search (ADR 0007). Never a public one: addresses are personal
    # data. Empty or unreachable: the forms ask only for the municipality.
    geocoder_url: str = "http://localhost:2322"

    # Our own ClamAV (clamd) as host:port, for the files of the qualifications. Empty: the pages do
    # not offer the upload. Set but unreachable: files are refused, never kept unchecked.
    document_scanner: str = ""

    # Phone line (app/phone, ADR 0011). When an operator can take a call: weekdays 1-7 and hours,
    # "1-5 09:00-18:00". Empty: nobody, the assistant leaves a request to be called back.
    phone_person_hours: str = ""
    phone_max_calls: int = 2  # at the same time: speech recognition needs the processor
    phone_speech_model: str = "small"  # a faster-whisper model: a name or a folder
    phone_clips_dir: str = ""  # sentences recorded by a person, <name>.wav (8 kHz, mono, 16 bit)
    phone_voice_url: str = ""  # our own Piper server, for what is not recorded
    phone_browser_calls: bool = False  # the simulated call of the demo, from a page of the site

    # Address the worker calls every minute to say it is alive (Uptime Kuma "push"). Empty: off.
    worker_heartbeat_url: SecretStr = SecretStr("")

    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_tls: Literal["none", "starttls", "ssl"] = "none"  # usually 587 starttls, 465 ssl
    smtp_user: str = ""  # empty: no login
    smtp_password: SecretStr = SecretStr("")
    mail_from: str = "prontoBadante <noreply@prontobadante.local>"
    mail_reply_to: str = ""  # a mailbox someone reads; empty: families are not told to reply

    @property
    def secure_cookies(self) -> bool:
        """False only for plain-HTTP local development: Safari drops `Secure` cookies there."""
        url = urlsplit(self.web_base_url)
        local = url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1")
        return self.app_env == "production" or not local

    @property
    def cors_origins(self) -> list[str]:
        """The web app's origin. In local development also its localhost/127.0.0.1 twin."""
        origin = self.web_base_url.rstrip("/")
        twin = {"localhost": "127.0.0.1", "127.0.0.1": "localhost"}
        host = urlsplit(origin).hostname or ""
        if self.app_env == "production" or host not in twin:
            return [origin]
        return [origin, origin.replace(host, twin[host], 1)]

    @model_validator(mode="after")
    def _no_smtp_password_in_clear(self) -> Self:
        if self.smtp_user and self.smtp_tls == "none":
            raise ValueError("SMTP_TLS must be starttls or ssl when SMTP_USER is set")
        return self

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

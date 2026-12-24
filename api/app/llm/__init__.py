"""LLM access layer. The ONLY place that talks to an LLM provider.

from app.llm import Prompt, get_llm_client, wrap_user_text
client = get_llm_client()
result = client.complete_json(prompt, MySchema, purpose=LlmPurpose.JUDGE, match_id=...)
"""

from pathlib import Path

from app.config import get_settings
from app.llm.calllog import CallLogger, DbCallLogger, MemoryCallLogger
from app.llm.client import LlmClient, Prompt
from app.llm.demo import DemoClient
from app.llm.errors import LlmError, LlmOutputError, LlmTransportError, MissingRecordingError
from app.llm.openrouter import OpenRouterClient
from app.llm.replay import RecordingClient, ReplayClient
from app.llm.text import wrap_user_text

__all__ = [
    "CallLogger",
    "DbCallLogger",
    "LlmClient",
    "LlmError",
    "LlmOutputError",
    "LlmTransportError",
    "MemoryCallLogger",
    "MissingRecordingError",
    "Prompt",
    "get_llm_client",
    "wrap_user_text",
]


def get_llm_client(logger: CallLogger | None = None) -> LlmClient:
    """Client for the configured LLM_MODE: live, replay (default, CI), demo or record."""
    settings = get_settings()
    logger = logger or DbCallLogger()
    recordings = Path(settings.llm_recordings_dir)
    if settings.llm_mode == "replay":
        return ReplayClient(recordings, logger)
    if settings.llm_mode == "demo":
        from app.matching import simulated  # it needs this package: imported when it is ready

        return DemoClient(recordings, logger, simulated.answer)

    def live() -> OpenRouterClient:
        key = settings.llm_api_key.get_secret_value()
        if not key:
            raise LlmError("LLM_API_KEY is empty: set it in .env or use LLM_MODE=replay")
        return OpenRouterClient(
            base_url=settings.llm_base_url,
            api_key=key,
            model=settings.llm_model,
            logger=logger,
            timeout_s=settings.llm_timeout_s,
            max_output_retries=settings.llm_max_output_retries,
            max_transport_retries=settings.llm_max_transport_retries,
        )

    if settings.llm_mode == "live":
        return live()
    if settings.llm_mode == "record":
        return RecordingClient(live(), recordings)
    raise LlmError(f"unknown LLM_MODE {settings.llm_mode!r} (live | replay | demo | record)")

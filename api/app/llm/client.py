"""Provider-agnostic LLM client interface (OpenAI-compatible chat API, OpenRouter by default).

Rules (see AGENTS.md):
- every output is parsed into a Pydantic model; invalid output is retried, never used;
- every call is logged in `llm_calls` with model, prompt version, tokens, cost, latency;
- no names, surnames or contacts are ever sent;
- free text from users is wrapped as delimited data (`wrap_user_text`), never as instructions.
"""

import uuid
from dataclasses import dataclass
from typing import Protocol, TypeVar

from pydantic import BaseModel

from app.models.enums import LlmPurpose

T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True)
class Prompt:
    name: str  # e.g. "judge"; also the folder of its replay recordings
    version: str  # e.g. "judge@1"; bump it and re-run evals on every change
    system: str
    user: str


class LlmClient(Protocol):
    model: str

    def complete_json(
        self,
        prompt: Prompt,
        schema: type[T],
        *,
        purpose: LlmPurpose,
        match_id: uuid.UUID | None = None,
    ) -> T:
        """Return the model output validated against `schema` (retry on invalid output)."""
        ...

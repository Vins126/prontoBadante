"""LLM_MODE=demo: the whole site works without a key, also for requests nobody recorded.

A recorded answer of the real model is used when there is one. Otherwise the answer is written by
fixed rules (`app/matching/simulated.py`) and logged under `SIMULATED_MODEL`, so the pages can say
that no AI judged that search. Never for tests or evals: those use `replay` and `live`.
"""

import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.llm.calllog import CallLogger, CallRecord
from app.llm.client import Prompt, T
from app.llm.errors import MissingRecordingError
from app.llm.replay import ReplayClient
from app.models.enums import LlmPurpose

SIMULATED_MODEL = "demo:rules"


class DemoClient:
    def __init__(
        self, root: Path, logger: CallLogger, answer: Callable[[Prompt], dict[str, Any]]
    ) -> None:
        self.model = "demo"
        self._replay = ReplayClient(root, logger)
        self._logger = logger
        self._answer = answer

    def complete_json(
        self,
        prompt: Prompt,
        schema: type[T],
        *,
        purpose: LlmPurpose,
        match_id: uuid.UUID | None = None,
    ) -> T:
        try:
            return self._replay.complete_json(prompt, schema, purpose=purpose, match_id=match_id)
        except MissingRecordingError:
            result = schema.model_validate(self._answer(prompt))
        self._logger.log(
            CallRecord(
                purpose=purpose,
                model=SIMULATED_MODEL,
                prompt_version=prompt.version,
                attempt=1,
                success=True,
                latency_ms=0,
                match_id=match_id,
            )
        )
        return result

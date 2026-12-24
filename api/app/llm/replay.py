"""Recorded LLM responses, so tests and CI never call a real model.

A recording is keyed by prompt name + sha256 of (system, user, schema name):
    api/tests/llm_recordings/<prompt name>/<sha256>.json
    {"prompt_version": "...", "model": "...", "response": {...}}

Record once with a real key:  LLM_MODE=record  (wraps the live client and saves every reply).
"""

import hashlib
import json
import uuid
from pathlib import Path

from app.llm.calllog import CallLogger, CallRecord
from app.llm.client import LlmClient, Prompt, T
from app.llm.errors import LlmOutputError, MissingRecordingError
from app.models.enums import LlmPurpose


def recording_key(prompt: Prompt, schema: type[T]) -> str:
    payload = json.dumps(
        {"system": prompt.system, "user": prompt.user, "schema": schema.__name__},
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def recording_path(root: Path, prompt: Prompt, schema: type[T]) -> Path:
    return root / prompt.name / f"{recording_key(prompt, schema)}.json"


class ReplayClient:
    def __init__(self, root: Path, logger: CallLogger, model: str = "replay") -> None:
        self.root = root
        self.model = model
        self._logger = logger

    def complete_json(
        self,
        prompt: Prompt,
        schema: type[T],
        *,
        purpose: LlmPurpose,
        match_id: uuid.UUID | None = None,
    ) -> T:
        path = recording_path(self.root, prompt, schema)
        if not path.exists():
            raise MissingRecordingError(
                f"No recording for {prompt.version} at {path}. Record it once with a real key: "
                "LLM_MODE=record LLM_API_KEY=... and run the same code path."
            )
        data = json.loads(path.read_text(encoding="utf-8"))
        try:
            result = schema.model_validate(data["response"])
        except ValueError as exc:
            raise LlmOutputError(f"recording {path.name} does not match {schema.__name__}") from exc
        self._logger.log(
            CallRecord(
                purpose=purpose,
                model=f"replay:{data.get('model', '?')}",
                prompt_version=prompt.version,
                attempt=1,
                success=True,
                latency_ms=0,
                match_id=match_id,
            )
        )
        return result


class RecordingClient:
    """Wraps a live client and saves every validated reply as a recording.

    A prompt already recorded is not paid for again, so an interrupted recording resumes where
    it stopped. To replace an answer, delete its file and record again.
    """

    def __init__(self, inner: LlmClient, root: Path) -> None:
        self.inner = inner
        self.root = root
        self.model = inner.model

    def complete_json(
        self,
        prompt: Prompt,
        schema: type[T],
        *,
        purpose: LlmPurpose,
        match_id: uuid.UUID | None = None,
    ) -> T:
        path = recording_path(self.root, prompt, schema)
        if path.exists():
            return schema.model_validate_json(
                json.dumps(json.loads(path.read_text(encoding="utf-8"))["response"])
            )
        result = self.inner.complete_json(prompt, schema, purpose=purpose, match_id=match_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(
                {
                    "prompt_version": prompt.version,
                    "model": self.inner.model,
                    "response": result.model_dump(mode="json"),
                },
                indent=2,
                ensure_ascii=False,
            )
            + "\n",
            encoding="utf-8",
        )
        return result

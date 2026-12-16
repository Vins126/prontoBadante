"""Live client for any OpenAI-compatible chat API (OpenRouter by default)."""

import json
import time
import uuid
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from typing import Any

import httpx
from pydantic import ValidationError

from app.llm.calllog import CallLogger, CallRecord
from app.llm.client import Prompt, T
from app.llm.errors import LlmOutputError, LlmTransportError
from app.models.enums import LlmPurpose

MAX_RETRY_AFTER_S = 60.0  # a provider must not park a worker for longer than this
RETRYABLE_STATUS = {408, 409, 425, 429, 500, 502, 503, 504}


def schema_instructions(schema: type[T]) -> str:
    return (
        "\n\nReply with a single JSON object, no prose and no code fences, valid against "
        f"this JSON Schema:\n{json.dumps(schema.model_json_schema(), ensure_ascii=False)}"
    )


def parse_output(raw: str, schema: type[T]) -> T:
    """Validate raw model output. Tolerates ```json fences, nothing else."""
    text = raw.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[4:] if text.lower().startswith("json") else text
    return schema.model_validate_json(text.strip())


def _describe_invalid(exc: ValueError) -> str:
    """Where the output is wrong, without its values: this text is stored in `llm_calls`
    and the output can repeat personal details written by families."""
    if isinstance(exc, ValidationError):
        return "; ".join(
            f"{'.'.join(str(part) for part in e['loc']) or 'body'}: {e['type']}"
            for e in exc.errors(include_input=False, include_url=False, include_context=False)
        )
    return type(exc).__name__


class OpenRouterClient:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        logger: CallLogger,
        timeout_s: float = 60.0,
        max_output_retries: int = 2,
        max_transport_retries: int = 3,
        app_url: str = "https://github.com/Vins126/prontoBadante",
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.model = model
        self._api_key = api_key
        self._logger = logger
        self._max_output_retries = max_output_retries
        self._max_transport_retries = max_transport_retries
        self._sleep = sleep
        self._http = httpx.Client(
            base_url=base_url.rstrip("/"),
            timeout=timeout_s,
            transport=transport,
            headers={"HTTP-Referer": app_url, "X-Title": "prontoBadante"},
        )

    def _redact(self, text: str) -> str:
        return text.replace(self._api_key, "***") if self._api_key else text

    def complete_json(
        self,
        prompt: Prompt,
        schema: type[T],
        *,
        purpose: LlmPurpose,
        match_id: uuid.UUID | None = None,
    ) -> T:
        messages: list[dict[str, str]] = [
            {"role": "system", "content": prompt.system + schema_instructions(schema)},
            {"role": "user", "content": prompt.user},
        ]
        attempt = 0
        last_error = ""
        for _ in range(self._max_output_retries + 1):
            content, record = self._post(messages, prompt, purpose, match_id, attempt)
            attempt = record.attempt
            try:
                result = parse_output(content, schema)
            except ValueError as exc:  # pydantic's ValidationError is a ValueError
                last_error = _describe_invalid(exc)[:500]
                self._logger.log(
                    replace(record, success=False, error=f"invalid output: {last_error[:300]}")
                )
                messages += [
                    {"role": "assistant", "content": content},
                    {
                        "role": "user",
                        "content": "Your previous reply was not valid JSON for the schema: "
                        f"{last_error}\nReply again with only the corrected JSON object.",
                    },
                ]
                continue
            self._logger.log(record)
            return result
        raise LlmOutputError(
            f"{prompt.version}: invalid output after {self._max_output_retries + 1} attempts: "
            f"{last_error[:200]}"
        )

    # ------------------------------------------------------------------ internals

    def _post(
        self,
        messages: list[dict[str, str]],
        prompt: Prompt,
        purpose: LlmPurpose,
        match_id: uuid.UUID | None,
        attempt: int,
    ) -> tuple[str, CallRecord]:
        """One HTTP exchange, with backoff on transient failures.

        Failed HTTP attempts are logged here; the successful one is returned unlogged so the
        caller can log it as valid or invalid output.
        """
        body = {
            "model": self.model,
            "messages": messages,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "usage": {"include": True},
        }
        for transport_try in range(self._max_transport_retries + 1):
            attempt += 1
            started = time.monotonic()
            error: str | None = None
            retry_after: float | None = None
            try:
                resp = self._http.post(
                    "/chat/completions",
                    json=body,
                    headers={"Authorization": f"Bearer {self._api_key}"},
                )
            except httpx.HTTPError as exc:
                error = f"transport: {type(exc).__name__}"
            else:
                latency = int((time.monotonic() - started) * 1000)
                if resp.status_code == 200:
                    parsed = self._parse_completion(resp)
                    if isinstance(parsed, str):
                        # OpenRouter can answer 200 with an error object (e.g. an upstream
                        # failure): treat it as transient, log it and retry.
                        error = parsed
                    else:
                        data, content = parsed
                        usage = data.get("usage") or {}
                        cost = usage.get("cost")
                        record = CallRecord(
                            purpose=purpose,
                            model=str(data.get("model") or self.model),
                            prompt_version=prompt.version,
                            attempt=attempt,
                            success=True,
                            latency_ms=latency,
                            input_tokens=usage.get("prompt_tokens"),
                            output_tokens=usage.get("completion_tokens"),
                            cost_usd=Decimal(str(cost)) if cost is not None else None,
                            match_id=match_id,
                        )
                        return content, record
                else:
                    error = f"HTTP {resp.status_code}: {self._redact(resp.text[:200])}"
                    if resp.status_code not in RETRYABLE_STATUS:
                        self._log_failure(prompt, purpose, match_id, attempt, error, latency)
                        raise LlmTransportError(f"{prompt.version}: {error}")
                    header = resp.headers.get("Retry-After")
                    retry_after = (
                        min(float(header), MAX_RETRY_AFTER_S)
                        if header and header.isdigit()
                        else None
                    )
            self._log_failure(
                prompt,
                purpose,
                match_id,
                attempt,
                error,
                int((time.monotonic() - started) * 1000),
            )
            if transport_try < self._max_transport_retries:
                self._sleep(retry_after if retry_after is not None else 2.0**transport_try)
        raise LlmTransportError(f"{prompt.version}: provider unavailable ({error})")

    def _parse_completion(self, resp: httpx.Response) -> tuple[dict[str, Any], str] | str:
        """Body and message content of a 200 reply, or an error description."""
        try:
            data = resp.json()
            content = data["choices"][0]["message"].get("content") or ""
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            return f"HTTP 200 without a completion: {self._redact(resp.text[:200])}"
        if not isinstance(data, dict) or not isinstance(content, str):
            return f"HTTP 200 without a completion: {self._redact(resp.text[:200])}"
        return data, content

    def _log_failure(
        self,
        prompt: Prompt,
        purpose: LlmPurpose,
        match_id: uuid.UUID | None,
        attempt: int,
        error: str,
        latency_ms: int,
    ) -> None:
        self._logger.log(
            CallRecord(
                purpose=purpose,
                model=self.model,
                prompt_version=prompt.version,
                attempt=attempt,
                success=False,
                latency_ms=latency_ms,
                error=error,
                match_id=match_id,
            )
        )

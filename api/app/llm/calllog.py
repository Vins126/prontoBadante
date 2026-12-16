"""Logging of every LLM call into `llm_calls`, in its own short transaction."""

import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.db import get_engine
from app.models import LlmCall
from app.models.enums import LlmPurpose


@dataclass(frozen=True)
class CallRecord:
    purpose: LlmPurpose
    model: str
    prompt_version: str
    attempt: int
    success: bool
    latency_ms: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    cost_usd: Decimal | None = None
    error: str | None = None
    match_id: uuid.UUID | None = None


class CallLogger(Protocol):
    def log(self, record: CallRecord) -> None: ...


class DbCallLogger:
    """Writes each call with its own session and commit: never inside the caller's transaction.

    `engine` defaults to the application database. The eval runner passes its scratch
    engine, so eval calls stay out of the application's `llm_calls`.
    """

    def __init__(self, engine: Engine | None = None) -> None:
        self._engine = engine

    def log(self, record: CallRecord) -> None:
        with Session(self._engine or get_engine()) as session, session.begin():
            session.add(
                LlmCall(
                    match_id=record.match_id,
                    purpose=record.purpose,
                    model=record.model,
                    prompt_version=record.prompt_version,
                    input_tokens=record.input_tokens,
                    output_tokens=record.output_tokens,
                    cost_usd=record.cost_usd,
                    latency_ms=record.latency_ms,
                    success=record.success,
                    attempt=record.attempt,
                    error=record.error,
                )
            )


class MemoryCallLogger:
    """For tests: keeps records in a list."""

    def __init__(self) -> None:
        self.records: list[CallRecord] = []

    def log(self, record: CallRecord) -> None:
        self.records.append(record)

"""The committed answers of the real model: complete, and in plain Italian (#72)."""

import json
import re
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_engine
from app.llm.calllog import MemoryCallLogger
from app.llm.replay import ReplayClient
from app.matching import service
from app.matching.criteria import SoftCriterion
from app.models import CareRequest
from app.models.enums import (
    Diet,
    FunctionalNeed,
    LanguageLevel,
    MatchStatus,
    QualificationType,
    RequestStatus,
    Skill,
)
from app.synthetic.generate import _municipalities, generate
from app.synthetic.load import load_all
from tests.test_matching_pipeline import seeded  # noqa: F401  (migrated and loaded database)

pytestmark = pytest.mark.db

API_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def session() -> Iterator[Session]:
    with Session(get_engine()) as s:
        yield s


# Words a recorded answer may use although they are also codes: they are Italian (or a proper
# name) and appear in the labels.
_ITALIAN_CODES = {"parkinson", "oss", "halal", "kosher"}


def _recorded_texts() -> Iterator[tuple[str, str]]:
    root = API_ROOT / "tests" / "llm_recordings"
    for path in sorted(root.glob("explain/*.json")):
        for c in json.loads(path.read_text(encoding="utf-8"))["response"]["candidates"]:
            for text in (*c["strengths"], *c["weaknesses"]):
                yield path.name, text
    for path in sorted(root.glob("judge/*.json")):
        for judgement in json.loads(path.read_text(encoding="utf-8"))["response"].values():
            yield path.name, judgement["reason"]


def test_recorded_answers_contain_no_codes() -> None:
    """#72: what the operator reads is plain Italian: no enum code, criterion or JSON field."""
    enums = (Skill, FunctionalNeed, Diet, LanguageLevel, QualificationType, SoftCriterion)
    codes = {e.value for enum in enums for e in enum} - _ITALIAN_CODES
    pattern = re.compile(rf"\b({'|'.join(sorted(codes))}|\w+_\w+)\b", re.IGNORECASE)
    found = [(name, text) for name, text in _recorded_texts() if pattern.search(text)]
    assert found == []


def test_recorded_explanations_mention_no_scores() -> None:
    pattern = re.compile(r"\b(vot[oi]|punteggi[o]?)\b|\b[1-5]\s*(/|su)\s*5\b", re.IGNORECASE)
    root = API_ROOT / "tests" / "llm_recordings" / "explain"
    names = {p.name for p in root.glob("*.json")}
    found = [(n, t) for n, t in _recorded_texts() if n in names and pattern.search(t)]
    assert names and found == []


def test_recordings_replay_for_every_synthetic_request(session, monkeypatch) -> None:
    """CI, the demo and the end-to-end tests match any demo request without a real model."""
    monkeypatch.setenv("MATCHING_TODAY", "2026-12-16")
    get_settings.cache_clear()
    try:
        client = ReplayClient(API_ROOT / "tests" / "llm_recordings", MemoryCallLogger())
        load_all(generate(42, 200, 30), _municipalities(), now=datetime.now(UTC))
        ids = list(session.scalars(select(CareRequest.id)))
        assert len(ids) == 30
        for request_id in ids:
            session.get(CareRequest, request_id).status = RequestStatus.IN_REVIEW
            session.commit()
            assert (
                service.execute_match(
                    session, service.create_match(session, request_id, enqueue=False)[0].id, client
                ).status
                is MatchStatus.COMPLETED
            )
    finally:
        monkeypatch.delenv("MATCHING_TODAY")
        get_settings.cache_clear()

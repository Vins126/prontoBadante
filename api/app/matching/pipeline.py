"""Pipeline step signatures. Implemented in lane D (docs/specs/D1..D4)."""

import math
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from sqlalchemy import Engine
from sqlalchemy.orm import Session

if TYPE_CHECKING:
    from app.llm.client import LlmClient

from app.matching.criteria import MAX_SCORE, MIN_SCORE, TOP_K, SoftCriterion


@dataclass(frozen=True)
class CriterionScore:
    score: int  # 1..5
    reason: str  # one sentence, must refer to facts present in the profiles


@dataclass(frozen=True)
class ScoredCandidate:
    caregiver_id: uuid.UUID
    distance_km: float
    scores: dict[SoftCriterion, CriterionScore]
    # Years in the skills the request needs: only to tell two equal candidates apart.
    relevant_years: int = 0
    percent: float = 0.0
    strengths: list[str] = field(default_factory=list)
    weaknesses: list[str] = field(default_factory=list)


def _normalised(weights: Mapping[SoftCriterion, float]) -> dict[SoftCriterion, float]:
    """Weights in `SoftCriterion` order, scaled to sum to 1. Zero weights are dropped."""
    unknown = set(weights) - set(SoftCriterion)
    if unknown:
        raise ValueError(f"unknown criteria in weights: {sorted(unknown)}")
    for c, w in weights.items():
        if not math.isfinite(w) or w < 0:
            raise ValueError(f"weight of {c} must be a finite number >= 0, got {w!r}")
    total = math.fsum(weights.values())
    if total <= 0:
        raise ValueError("at least one weight must be > 0")
    return {c: weights[c] / total for c in SoftCriterion if weights.get(c, 0) > 0}


def weighted_percent(
    scores: Mapping[SoftCriterion, CriterionScore], weights: Mapping[SoftCriterion, float]
) -> float:
    """percent = sum_c w_c * (s_c - 1) / 4 * 100 with normalised weights, 2 decimals.

    Every criterion with a positive weight must be scored 1..5: a missing or out-of-range
    score is an error, never silently treated as some default.
    """
    normalised = _normalised(weights)
    total = 0.0
    for c, w in normalised.items():
        if c not in scores:
            raise ValueError(f"missing score for criterion {c}")
        s = scores[c].score
        if not MIN_SCORE <= s <= MAX_SCORE:
            raise ValueError(f"score of {c} must be in {MIN_SCORE}..{MAX_SCORE}, got {s!r}")
        total += w * (s - MIN_SCORE) / (MAX_SCORE - MIN_SCORE)
    return round(min(100.0, max(0.0, total * 100)), 2)


def rank_all(
    candidates: Sequence[ScoredCandidate], weights: Mapping[SoftCriterion, float]
) -> list[ScoredCandidate]:
    """Everybody judged, with percent set. Percent desc, distance asc, relevant years desc, then
    caregiver id: a total order, so the result does not depend on the order of `candidates`."""
    rated = [replace(c, percent=weighted_percent(c.scores, weights)) for c in candidates]
    rated.sort(key=lambda c: (-c.percent, c.distance_km, -c.relevant_years, c.caregiver_id))
    return rated


def decide(
    candidates: Sequence[ScoredCandidate], weights: dict[SoftCriterion, float]
) -> list[ScoredCandidate]:
    """Step 4: weighted MCDA. Deterministic, no LLM. Returns the top 3 with percent set."""
    return rank_all(candidates, weights)[:TOP_K]


def run_match(
    session: Session, request_id: uuid.UUID, client: "LlmClient | None" = None
) -> uuid.UUID:
    """Create and run a match synchronously (no job), with the configured LLM client.

    Entry point for scripts and the eval runner; the API goes through the worker instead.
    Without `client`, LLM calls are logged in the database `session` is bound to (the eval
    scratch schema, for the eval runner). Returns the completed match id.
    """
    from app.llm import get_llm_client
    from app.llm.calllog import DbCallLogger
    from app.matching.service import create_match, execute_match

    if client is None:
        bind = session.get_bind()
        engine = bind if isinstance(bind, Engine) else bind.engine
        client = get_llm_client(DbCallLogger(engine))
    match, _ = create_match(session, request_id, enqueue=False)
    return execute_match(session, match.id, client).id

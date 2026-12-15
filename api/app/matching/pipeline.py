"""Pipeline step signatures. Implemented in lane D (docs/specs/D1..D4)."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field

from app.matching.criteria import SoftCriterion


@dataclass(frozen=True)
class CriterionScore:
    score: int  # 1..5
    reason: str  # one sentence, must refer to facts present in the profiles


@dataclass(frozen=True)
class ScoredCandidate:
    caregiver_id: uuid.UUID
    distance_km: float
    scores: dict[SoftCriterion, CriterionScore]
    percent: float = 0.0
    strengths: list[str] = field(default_factory=list)
    weaknesses: list[str] = field(default_factory=list)


def decide(
    candidates: Sequence[ScoredCandidate], weights: dict[SoftCriterion, float]
) -> list[ScoredCandidate]:
    """Step 4: weighted MCDA. Deterministic, no LLM. Returns the top 3 with percent set."""
    raise NotImplementedError("lane D: docs/specs/D2-decision-model.md")

"""The learned model next to the explicit one, in the worker's log only (#104, ADR 0009).

It runs after the proposals are saved, so it cannot change them, and nothing shows it. Off unless
SHADOW_MODEL names a file and LightGBM is installed (dependency group `learning`).
"""

import json
import logging
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.matching.criteria import SoftCriterion
from app.matching.pipeline import ScoredCandidate, weighted_percent

log = logging.getLogger("shadow")

# It tells whether the caregiver has the gender the family prefers: the learned model never sees it.
FEATURES: tuple[str, ...] = tuple(
    c.value for c in SoftCriterion if c is not SoftCriterion.INTIMATE_CARE_PREFERENCE
)


@dataclass(frozen=True)
class ModelFile:
    features: tuple[str, ...]
    answers: int
    synthetic: bool
    model: str  # LightGBM text format: data, not code

    def to_json(self) -> dict[str, Any]:
        return asdict(self)


@lru_cache(maxsize=1)
def _load(path: Path) -> Any:
    import lightgbm as lgb

    data = json.loads(path.read_text())
    if tuple(data["features"]) != FEATURES:
        raise ValueError("the model was trained on other criteria: train it again")
    if data["synthetic"]:
        raise ValueError("the model was trained on invented answers")
    return lgb.Booster(model_str=data["model"])


def log_ranking(
    match_id: uuid.UUID,
    candidates: Sequence[ScoredCandidate],
    weights: Mapping[SoftCriterion, float],
) -> None:
    """Never raises: a problem here must not touch a search that went well."""
    path = get_settings().shadow_model
    if not path or not candidates:
        return
    try:
        # As in `decide`: position 1 is the first of the explicit model.
        explicit = sorted(
            candidates,
            key=lambda c: (-weighted_percent(c.scores, weights), c.distance_km, c.caregiver_id),
        )
        rows = [[c.scores[SoftCriterion(name)].score for name in FEATURES] for c in explicit]
        liked = _load(Path(path)).predict(rows)
        learned = sorted(range(1, len(rows) + 1), key=lambda i: (-liked[i - 1], i))
        log.info("shadow ranking of match %s: %s", match_id, learned)
    except Exception as exc:
        log.warning("no shadow ranking for match %s: %s", match_id, type(exc).__name__)

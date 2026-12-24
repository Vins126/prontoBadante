"""Learning from the answers of the families, offline (#104, ADR 0009). It never ranks anybody.

    uv run python -m app.matching.learning compare              # learned model vs explicit weights
    uv run python -m app.matching.learning train --out FILE     # a model for SHADOW_MODEL
    uv run python -m app.matching.learning compare --synthetic  # tries the pipeline, no database

A case is one proposal with its answer: seven scores from 1 to 5 and yes or no. No identifier, no
text, no age, no gender; `intimate_care_preference` is left out because it tells the gender.
Few answers teach nothing: below the minimum it refuses to train.
"""

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np
from numpy.typing import NDArray
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_engine
from app.llm.demo import SIMULATED_MODEL
from app.matching.criteria import DEFAULT_WEIGHTS, MAX_SCORE, MIN_SCORE, SoftCriterion
from app.matching.shadow import FEATURES, ModelFile
from app.models import Match, MatchCandidate, PastOutcome, ScoringWeights
from app.models.enums import FollowUpStatus, MatchOutcome

MIN_OUTCOMES = 200
MIN_EACH_ANSWER = 40  # of yes and of no
FOLDS = 5
ROUNDS = 60
SEED = 42

Floats = NDArray[np.float64]

_PARAMS: dict[str, Any] = {
    "objective": "binary",
    "num_leaves": 4,  # small on purpose: hundreds of cases, not millions
    "min_data_in_leaf": 15,
    "learning_rate": 0.05,
    # A better score can never lower the result: easier to defend in front of a family.
    "monotone_constraints": [1] * len(FEATURES),
    "verbosity": -1,
    "seed": SEED,
    "deterministic": True,
    "force_row_wise": True,
    "num_threads": 1,
}


class NotEnoughOutcomesError(ValueError):
    """Too few answers to learn anything."""


@dataclass(frozen=True)
class Case:
    scores: tuple[int, ...]  # in the order of FEATURES
    explicit: float  # what the explicit model says, with the weights of that search
    good: bool


def is_good(outcome: str, follow_up: str | None) -> bool | None:
    """The family said yes, and nobody reported problems. None: no answer, nothing to learn."""
    if outcome == MatchOutcome.NO_ANSWER.value:
        return None
    return outcome == MatchOutcome.ACCEPTED.value and follow_up != FollowUpStatus.ISSUES.value


def explicit_percent(scores: Mapping[str, int], weights: Mapping[str, float]) -> float:
    """The explicit model on the same seven scores, so that the two see the same things."""
    used = {name: weights.get(name, 0.0) for name in FEATURES}
    total = sum(used.values())
    if total <= 0:
        return 0.0
    return sum(w * (scores[n] - MIN_SCORE) for n, w in used.items()) / (
        total * (MAX_SCORE - MIN_SCORE)
    )


def make_case(
    scores: Mapping[str, int], weights: Mapping[str, float], outcome: str, follow_up: str | None
) -> Case | None:
    good = is_good(outcome, follow_up)
    if good is None or any(name not in scores for name in FEATURES):
        return None
    return Case(tuple(scores[n] for n in FEATURES), explicit_percent(scores, weights), good)


def load_cases(session: Session) -> list[Case]:
    """Proposals with an answer, and what stays of the erased ones."""
    weights = {w.version: w.weights for w in session.scalars(select(ScoringWeights))}
    rows = session.execute(
        select(
            MatchCandidate.criterion_scores,
            Match.weights_version,
            Match.outcome,
            Match.follow_up_status,
        )
        .join(Match, Match.selected_candidate_id == MatchCandidate.id)
        # Answers written by rules in the demo teach nothing.
        .where(Match.outcome.is_not(None), Match.model != SIMULATED_MODEL)
        .order_by(Match.created_at, Match.id)
    )
    found = [
        make_case(
            {k: v["score"] for k, v in scores.items() if isinstance(v, dict)},
            weights[version],
            outcome,
            follow_up,
        )
        for scores, version, outcome, follow_up in rows
        if outcome is not None
    ]
    past = session.scalars(select(PastOutcome).order_by(PastOutcome.id))
    found += [
        make_case(p.criterion_scores, weights[p.weights_version], p.outcome, p.follow_up_status)
        for p in past
    ]
    return [case for case in found if case is not None]


def synthetic_cases(count: int, seed: int = SEED) -> list[Case]:
    """Invented answers that follow an invented rule. Good for one thing: trying the code."""
    random = np.random.default_rng(seed)
    weights = {c.value: w for c, w in DEFAULT_WEIGHTS.items()}
    cases = []
    for _ in range(count):
        scores = {name: int(random.integers(MIN_SCORE, MAX_SCORE + 1)) for name in FEATURES}
        liking = 0.9 * (scores[SoftCriterion.LANGUAGE.value] - 3)
        liking += 0.6 * (scores[SoftCriterion.PROXIMITY.value] - 3)
        yes = bool(random.random() < 1 / (1 + np.exp(-liking)))
        cases.append(Case(tuple(scores.values()), explicit_percent(scores, weights), yes))
    return cases


def check_enough(cases: Sequence[Case]) -> None:
    good = sum(c.good for c in cases)
    if len(cases) < MIN_OUTCOMES or min(good, len(cases) - good) < MIN_EACH_ANSWER:
        raise NotEnoughOutcomesError(
            f"{len(cases)} answers, {good} good and {len(cases) - good} not: at least "
            f"{MIN_OUTCOMES} are needed, with {MIN_EACH_ANSWER} of each kind"
        )


def _fit(x: Floats, y: Floats) -> Any:
    data = lgb.Dataset(x, label=y, feature_name=list(FEATURES), params={"verbosity": -1})
    return lgb.train(_PARAMS, data, num_boost_round=ROUNDS)


def _matrix(cases: Sequence[Case]) -> tuple[Floats, Floats]:
    x = np.array([c.scores for c in cases], dtype=np.float64)
    return x, np.array([c.good for c in cases], dtype=np.float64)


def train(cases: Sequence[Case], *, synthetic: bool) -> ModelFile:
    check_enough(cases)
    booster = _fit(*_matrix(cases))
    return ModelFile(
        features=FEATURES, answers=len(cases), synthetic=synthetic, model=booster.model_to_string()
    )


def ordering(values: Floats, y: Floats) -> float:
    """Of two proposals, one liked and one not: how often the liked one is above (AUC).
    0.5 is chance; a tie counts half."""
    good, bad = values[y == 1], values[y == 0]
    difference = good[:, None] - bad[None, :]
    return float(((difference > 0) + 0.5 * (difference == 0)).mean())


@dataclass(frozen=True)
class Comparison:
    answers: int
    good: int
    explicit: float
    learned: float
    # 95% interval of learned minus explicit, resampling the answers.
    low: float
    high: float


def compare(cases: Sequence[Case]) -> Comparison:
    """Both models on the same answers, which the learned one has not seen (5 folds)."""
    check_enough(cases)
    x, y = _matrix(cases)
    explicit = np.array([c.explicit for c in cases], dtype=np.float64)
    random = np.random.default_rng(SEED)
    fold = np.empty(len(cases), dtype=np.int64)
    for answer in (0, 1):  # the same share of yes in every fold
        members = random.permutation(np.flatnonzero(y == answer))
        fold[members] = np.arange(len(members)) % FOLDS
    learned = np.empty(len(cases), dtype=np.float64)
    for k in range(FOLDS):
        learned[fold == k] = _fit(x[fold != k], y[fold != k]).predict(x[fold == k])
    differences: list[float] = []
    while len(differences) < 1000:
        pick = random.integers(0, len(cases), len(cases))
        if 0 < y[pick].sum() < len(pick):
            differences.append(ordering(learned[pick], y[pick]) - ordering(explicit[pick], y[pick]))
    low, high = np.percentile(differences, [2.5, 97.5])
    return Comparison(
        answers=len(cases),
        good=int(y.sum()),
        explicit=ordering(explicit, y),
        learned=ordering(learned, y),
        low=float(low),
        high=float(high),
    )


def report(result: Comparison, *, synthetic: bool) -> str:
    lines = []
    if synthetic:
        lines.append("INVENTED ANSWERS: this tries the code. It says nothing about quality.")
    lines += [
        f"answers: {result.answers} ({result.good} good)",
        "right order between a liked proposal and one that was not (0.5 is chance):",
        f"  explicit weights  {result.explicit:.3f}",
        f"  learned model     {result.learned:.3f}",
        f"  difference        {result.learned - result.explicit:+.3f}"
        f"  (95%: {result.low:+.3f} to {result.high:+.3f})",
        "What would justify a change: docs/adr/0009-learned-ranking-in-shadow.md",
    ]
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="app.matching.learning")
    parser.add_argument("command", choices=["compare", "train"])
    parser.add_argument("--synthetic", action="store_true", help="invented answers, no database")
    parser.add_argument("--out", type=Path, help="where `train` writes the model")
    args = parser.parse_args(argv)
    if args.command == "train" and args.out is None:
        parser.error("train needs --out")
    if args.synthetic:
        cases = synthetic_cases(1000)
    else:
        with Session(get_engine()) as session:
            cases = load_cases(session)
    try:
        if args.command == "compare":
            print(report(compare(cases), synthetic=args.synthetic))
        else:
            model = train(cases, synthetic=args.synthetic)
            args.out.write_text(json.dumps(model.to_json()))
            print(f"model trained on {model.answers} answers: {args.out}")
    except NotEnoughOutcomesError as exc:
        print(f"not trained: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

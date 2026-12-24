import uuid
from dataclasses import replace
from typing import Any

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from app.matching.criteria import DEFAULT_WEIGHTS, TOP_K, SoftCriterion
from app.matching.pipeline import CriterionScore, ScoredCandidate, decide, weighted_percent

CRITERIA = list(SoftCriterion)


def cand(
    scores: dict[SoftCriterion, int] | int,
    distance_km: float = 5.0,
    caregiver_id: uuid.UUID | None = None,
) -> ScoredCandidate:
    if isinstance(scores, int):
        scores = dict.fromkeys(CRITERIA, scores)
    return ScoredCandidate(
        caregiver_id=caregiver_id or uuid.uuid4(),
        distance_km=distance_km,
        scores={c: CriterionScore(score=s, reason="test") for c, s in scores.items()},
    )


# --- strategies --------------------------------------------------------------------------

score = st.integers(min_value=1, max_value=5)
score_maps = st.fixed_dictionaries(dict.fromkeys(CRITERIA, score))


@st.composite
def weight_maps(draw: st.DrawFn) -> dict[SoftCriterion, float]:
    weights = draw(
        st.fixed_dictionaries(
            dict.fromkeys(
                CRITERIA,
                st.floats(min_value=0, max_value=10, allow_nan=False) | st.just(0.0),
            )
        )
    )
    assume(sum(weights.values()) > 0)
    return weights


@st.composite
def candidate_lists(draw: st.DrawFn) -> list[ScoredCandidate]:
    ids = draw(st.lists(st.integers(0, 2**128 - 1), unique=True, max_size=10))
    return [
        cand(
            draw(score_maps),
            distance_km=draw(st.sampled_from([0.0, 1.5, 5.0, 12.25, 30.0])),
            caregiver_id=uuid.UUID(int=i),
        )
        for i in ids
    ]


# --- acceptance criteria (Hypothesis) ----------------------------------------------------


@given(score_maps, weight_maps())
def test_percent_is_between_0_and_100(scores: dict[SoftCriterion, int], weights: Any) -> None:
    (out,) = decide([cand(scores)], weights)
    assert 0 <= out.percent <= 100
    assert out.percent == round(out.percent, 2)


@given(weight_maps())
def test_all_fives_is_100_and_all_ones_is_0(weights: dict[SoftCriterion, float]) -> None:
    top, bottom = decide([cand(5), cand(1)], weights)
    assert top.percent == 100
    assert bottom.percent == 0


@given(score_maps, weight_maps(), st.sampled_from(CRITERIA), st.integers(1, 4))
def test_raising_one_score_never_lowers_percent(
    scores: dict[SoftCriterion, int],
    weights: dict[SoftCriterion, float],
    criterion: SoftCriterion,
    bump: int,
) -> None:
    raised = scores | {criterion: min(5, scores[criterion] + bump)}
    (before,) = decide([cand(scores)], weights)
    (after,) = decide([cand(raised)], weights)
    assert after.percent >= before.percent


@given(candidate_lists(), weight_maps(), st.randoms(use_true_random=False))
def test_result_is_independent_of_input_order(
    candidates: list[ScoredCandidate], weights: dict[SoftCriterion, float], rnd: Any
) -> None:
    shuffled = list(candidates)
    rnd.shuffle(shuffled)
    assert decide(candidates, weights) == decide(shuffled, weights)


@given(candidate_lists(), weight_maps())
def test_returns_top_k_sorted(
    candidates: list[ScoredCandidate], weights: dict[SoftCriterion, float]
) -> None:
    out = decide(candidates, weights)
    assert len(out) == min(TOP_K, len(candidates))
    keys = [(-c.percent, c.distance_km, c.caregiver_id) for c in out]
    assert keys == sorted(keys)
    # nobody left out ranks above the last one returned
    if out:
        everyone = {c.caregiver_id: weighted_percent(c.scores, weights) for c in candidates}
        chosen = {c.caregiver_id for c in out}
        last = keys[-1]
        for c in candidates:
            if c.caregiver_id not in chosen:
                assert (-everyone[c.caregiver_id], c.distance_km, c.caregiver_id) > last


# --- worked examples ---------------------------------------------------------------------


def test_formula_with_default_weights() -> None:
    scores = dict.fromkeys(CRITERIA, 3) | {
        SoftCriterion.SKILLS_FIT: 5,  # 0.25 * 1.00
        SoftCriterion.EXPERIENCE: 4,  # 0.15 * 0.75
        SoftCriterion.LANGUAGE: 1,  # 0.15 * 0.00
    }
    # rest at 3 -> 0.5 each: (0.10 + 0.05 + 0.05 + 0.15 + 0.10) * 0.5 = 0.225
    expected = (0.25 + 0.1125 + 0.0 + 0.225) * 100
    assert weighted_percent(cand(scores).scores, DEFAULT_WEIGHTS) == round(expected, 2) == 58.75


def test_rounded_to_two_decimals() -> None:
    weights = {SoftCriterion.SKILLS_FIT: 1.0, SoftCriterion.LANGUAGE: 2.0}
    scores = cand({SoftCriterion.SKILLS_FIT: 2, SoftCriterion.LANGUAGE: 1}).scores
    assert weighted_percent(scores, weights) == 8.33  # 1/3 * 0.25 * 100 = 8.333...


def test_weights_are_normalised() -> None:
    scores = cand({c: (i % 5) + 1 for i, c in enumerate(CRITERIA)}).scores
    scaled = {c: w * 7.5 for c, w in DEFAULT_WEIGHTS.items()}
    assert weighted_percent(scores, scaled) == weighted_percent(scores, DEFAULT_WEIGHTS)


def test_zero_weight_criteria_do_not_need_a_score() -> None:
    weights = {SoftCriterion.SKILLS_FIT: 1.0, SoftCriterion.HABITS: 0.0}
    assert weighted_percent(cand({SoftCriterion.SKILLS_FIT: 4}).scores, weights) == 75.0


def test_weights_keyed_by_plain_strings_work() -> None:
    """Weights loaded from `scoring_weights` JSON have str keys."""
    from_db: Any = {c.value: w for c, w in DEFAULT_WEIGHTS.items()}
    c = cand(4)
    assert decide([c], from_db)[0].percent == 75.0


def test_ties_broken_by_distance_then_id() -> None:
    a, b = sorted([uuid.uuid4(), uuid.uuid4()])
    far = cand(4, distance_km=10.0, caregiver_id=uuid.UUID(int=0))
    near_b = cand(4, distance_km=2.0, caregiver_id=b)
    near_a = cand(4, distance_km=2.0, caregiver_id=a)
    best = cand(5, distance_km=50.0)
    worst = cand(1, distance_km=0.0)
    out = decide([worst, far, near_b, best, near_a], DEFAULT_WEIGHTS)
    assert [c.caregiver_id for c in out] == [best.caregiver_id, a, b]
    assert [c.percent for c in out] == [100.0, 75.0, 75.0]


def test_equal_candidates_are_told_apart_by_their_relevant_years() -> None:
    first_id, last_id = sorted([uuid.uuid4(), uuid.uuid4()])
    new = cand(4, distance_km=2.0, caregiver_id=first_id)
    expert = replace(cand(4, distance_km=2.0, caregiver_id=last_id), relevant_years=12)
    nearer = cand(4, distance_km=1.0)
    out = decide([new, expert, nearer], DEFAULT_WEIGHTS)
    assert [c.caregiver_id for c in out] == [nearer.caregiver_id, last_id, first_id]


def test_returned_candidates_keep_their_data() -> None:
    c = cand(3)
    (out,) = decide([c], DEFAULT_WEIGHTS)
    assert out.percent == 50.0
    assert (out.caregiver_id, out.distance_km, out.scores) == (
        c.caregiver_id,
        c.distance_km,
        c.scores,
    )
    assert c.percent == 0.0  # input not mutated


def test_fewer_than_top_k_and_empty() -> None:
    assert decide([], DEFAULT_WEIGHTS) == []
    assert len(decide([cand(3), cand(4)], DEFAULT_WEIGHTS)) == 2
    assert len(decide([cand(3) for _ in range(10)], DEFAULT_WEIGHTS)) == TOP_K


# --- invalid input is rejected, never guessed ---------------------------------------------


def test_missing_score_is_an_error() -> None:
    scores = dict.fromkeys(CRITERIA, 3)
    del scores[SoftCriterion.PROXIMITY]
    with pytest.raises(ValueError, match="missing score"):
        decide([cand(scores)], DEFAULT_WEIGHTS)


@pytest.mark.parametrize("bad", [0, 6, -1])
def test_out_of_range_score_is_an_error(bad: int) -> None:
    with pytest.raises(ValueError, match=r"must be in 1\.\.5"):
        decide([cand(dict.fromkeys(CRITERIA, 3) | {SoftCriterion.HABITS: bad})], DEFAULT_WEIGHTS)


@pytest.mark.parametrize(
    ("weights", "message"),
    [
        (DEFAULT_WEIGHTS | {SoftCriterion.HABITS: -0.1}, "finite number >= 0"),
        (DEFAULT_WEIGHTS | {SoftCriterion.HABITS: float("nan")}, "finite number >= 0"),
        (DEFAULT_WEIGHTS | {SoftCriterion.HABITS: float("inf")}, "finite number >= 0"),
        (dict.fromkeys(CRITERIA, 0.0), "at least one weight"),
        ({}, "at least one weight"),
        (DEFAULT_WEIGHTS | {"not_a_criterion": 0.1}, "unknown criteria"),
    ],
)
def test_invalid_weights_are_errors(weights: Any, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        decide([cand(3)], weights)

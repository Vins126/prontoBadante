# ruff: noqa: F401, F811 - the fixtures imported below are also arguments
"""The learned model stays in the shadow (#104): it refuses few answers and moves no proposal."""

import json
import logging
import uuid

import numpy as np
import pytest
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.matching import learning, shadow
from app.matching.criteria import SoftCriterion
from app.matching.learning import Case, NotEnoughOutcomesError
from app.matching.pipeline import CriterionScore, ScoredCandidate, decide
from app.models import Match, PastOutcome
from app.models.enums import MatchOutcome
from tests.test_matching_pipeline import FakeLlm, _request_with, _run, seeded, session


@pytest.fixture
def model_file(tmp_path, monkeypatch):
    """A trained model in use. The answers are invented; the mark is removed for the test."""
    path = tmp_path / "model.json"
    model = learning.train(learning.synthetic_cases(400), synthetic=False)
    path.write_text(json.dumps(model.to_json()))
    monkeypatch.setenv("SHADOW_MODEL", str(path))
    get_settings.cache_clear()
    shadow._load.cache_clear()
    yield path
    monkeypatch.undo()
    get_settings.cache_clear()
    shadow._load.cache_clear()


def _cases(good: int, bad: int) -> list[Case]:
    return [Case((3,) * 7, 0.5, True)] * good + [Case((3,) * 7, 0.5, False)] * bad


@pytest.mark.parametrize(("good", "bad"), [(0, 0), (159, 40), (161, 39), (39, 400)])
def test_few_answers_are_refused(good: int, bad: int) -> None:
    for use in (learning.compare, lambda cases: learning.train(cases, synthetic=False)):
        with pytest.raises(NotEnoughOutcomesError):
            use(_cases(good, bad))
    learning.check_enough(_cases(160, 40))


def test_the_model_sees_neither_gender_nor_identifiers() -> None:
    assert set(shadow.FEATURES) == {c.value for c in SoftCriterion} - {"intimate_care_preference"}
    assert set(Case.__dataclass_fields__) == {"scores", "explicit", "good"}


@pytest.mark.parametrize(
    ("outcome", "follow_up", "good"),
    [
        ("accepted", None, True),
        ("accepted", "going_well", True),
        ("accepted", "ended", True),
        ("accepted", "issues", False),
        ("declined", None, False),
        ("no_answer", None, None),
    ],
)
def test_what_counts_as_a_good_proposal(outcome, follow_up, good) -> None:
    assert learning.is_good(outcome, follow_up) is good


def test_the_order_is_measured_right() -> None:
    y = np.array([1.0, 1.0, 0.0, 0.0])
    assert learning.ordering(np.array([4.0, 3.0, 2.0, 1.0]), y) == 1
    assert learning.ordering(np.array([1.0, 2.0, 3.0, 4.0]), y) == 0
    assert learning.ordering(np.array([1.0, 1.0, 1.0, 1.0]), y) == 0.5
    assert learning.ordering(np.array([4.0, 2.0, 2.0, 1.0]), y) == 0.875


def test_the_pipeline_finds_a_rule_that_is_there_and_none_where_there_is_none() -> None:
    cases = learning.synthetic_cases(800)
    result = learning.compare(cases)
    assert result.learned > result.explicit and result.low > 0
    assert learning.compare(cases) == result  # same answers, same numbers
    random = np.random.default_rng(1)
    noise = [Case(c.scores, c.explicit, bool(random.integers(2))) for c in cases]
    nothing = learning.compare(noise)
    assert nothing.low < 0 < nothing.high


def test_a_better_score_never_lowers_the_result(model_file) -> None:
    booster = shadow._load(model_file)
    low = np.full((7, 7), 3.0)
    assert (booster.predict(low + np.eye(7)) >= booster.predict(low) - 1e-9).all()


def test_invented_answers_are_never_reported_as_quality(tmp_path, monkeypatch, capsys) -> None:
    assert learning.main(["compare", "--synthetic"]) == 0
    assert capsys.readouterr().out.startswith("INVENTED ANSWERS")
    path = tmp_path / "invented.json"
    assert learning.main(["train", "--synthetic", "--out", str(path)]) == 0
    with pytest.raises(ValueError, match="invented"):
        shadow._load(path)


def _candidates() -> list[ScoredCandidate]:
    return [
        ScoredCandidate(
            uuid.UUID(int=i),
            float(i),
            {c: CriterionScore(1 + (i * 3 + n) % 5, "x") for n, c in enumerate(SoftCriterion)},
        )
        for i in range(6)
    ]


def test_only_positions_are_logged(model_file, caplog) -> None:
    caplog.set_level(logging.INFO, logger="shadow")
    logging.getLogger("shadow").disabled = False  # Alembic turns off existing loggers
    match_id = uuid.uuid4()
    weights = dict.fromkeys(SoftCriterion, 1.0)
    candidates = _candidates()
    before = decide(candidates, weights)
    shadow.log_ranking(match_id, candidates, weights)
    text, positions = caplog.records[-1].getMessage().split(": ")
    assert text == f"shadow ranking of match {match_id}"
    assert sorted(json.loads(positions)) == [1, 2, 3, 4, 5, 6]
    assert decide(candidates, weights) == before


@pytest.mark.parametrize("content", ["not json", '{"features": ["gender"], "synthetic": false}'])
def test_a_broken_model_does_not_stop_a_search(model_file, caplog, content: str) -> None:
    logging.getLogger("shadow").disabled = False
    model_file.write_text(content)
    shadow._load.cache_clear()
    shadow.log_ranking(uuid.uuid4(), _candidates(), dict.fromkeys(SoftCriterion, 1.0))
    assert "no shadow ranking" in caplog.text


@pytest.mark.db
def test_the_three_proposed_are_the_same_with_and_without_it(
    session: Session, monkeypatch, model_file, caplog
) -> None:
    caplog.set_level(logging.INFO, logger="shadow")
    logging.getLogger("shadow").disabled = False
    request = _request_with(session, lambda n: n >= 4)

    def proposed() -> list[tuple[uuid.UUID, int, object]]:
        match = _run(session, request.id, FakeLlm())
        return [(c.caregiver_id, c.rank, c.score_percent) for c in match.candidates]

    with_it = proposed()
    assert "shadow ranking of match" in caplog.text
    monkeypatch.delenv("SHADOW_MODEL")
    get_settings.cache_clear()
    caplog.clear()
    assert proposed() == with_it and len(with_it) == 3
    assert caplog.text == ""


@pytest.mark.db
def test_answers_come_from_matches_and_from_erased_requests(session: Session) -> None:
    session.execute(delete(PastOutcome))
    session.execute(update(Match).values(outcome=None))
    session.commit()
    match = _run(session, _request_with(session, lambda n: n >= 1).id, FakeLlm())
    match = session.get(Match, match.id)
    first = match.candidates[0]
    match.selected_candidate_id = first.id
    match.outcome = MatchOutcome.ACCEPTED
    scores = {name: 5 for name in shadow.FEATURES}
    for outcome in ("declined", "no_answer"):
        session.add(
            PastOutcome(
                year=2026,
                care_type="day",
                outcome=outcome,
                rank=1,
                criterion_scores=scores,
                model="m",
                prompt_version="p",
                weights_version=match.weights_version,
            )
        )
    session.flush()
    kept, erased = learning.load_cases(session)
    assert kept.good and kept.scores == tuple(
        first.criterion_scores[name]["score"] for name in shadow.FEATURES
    )
    assert (erased.good, erased.scores, round(erased.explicit, 6)) == (False, (5,) * 7, 1.0)
    session.rollback()
    match = session.get(Match, match.id)
    match.selected_candidate_id = None
    session.commit()


@pytest.mark.db
def test_the_command_refuses_a_database_without_enough_answers(session, tmp_path, capsys) -> None:
    path = tmp_path / "model.json"
    assert learning.main(["train", "--out", str(path)]) == 1
    assert "not trained" in capsys.readouterr().err
    assert not path.exists()

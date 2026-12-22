# ruff: noqa: F401, F811 - the fixtures imported below are also arguments
"""Fairness of the proposals (#103): same profile, other gender or age, same percentage."""

import uuid
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.llm.calllog import MemoryCallLogger
from app.llm.replay import ReplayClient
from app.matching import fairness
from app.matching.criteria import SoftCriterion
from app.matching.pipeline import weighted_percent
from app.matching.service import MAX_JUDGED, judge_pool, load_pool
from app.models import Caregiver, CareRequest, Match
from app.models.enums import Gender
from tests.test_matching_pipeline import FakeLlm, seeded, session

pytestmark = pytest.mark.db
TODAY = fairness.RECORDED_ON
NEEDS = {"summary": "Assistenza diurna.", "needs": ["compagnia"]}


def _judge(session: Session, request: CareRequest):  # type: ignore[no-untyped-def]
    """Judge a whole pool: the fake model scores the exact text it receives."""
    session.flush()
    session.expire_all()
    client = FakeLlm(logger=MemoryCallLogger())
    pool = load_pool(session, Match(request_id=request.id, weights_version=1), TODAY)
    judged = judge_pool(client, pool, NEEDS)
    percents = {c.caregiver_id: weighted_percent(c.scores, pool.weights) for c in judged}
    return percents, {p.user for p in client.prompts}, judged, pool


def _request(session: Session) -> CareRequest:
    """A request whose whole pool is judged, so nobody enters or leaves it."""
    for request in session.scalars(select(CareRequest).order_by(CareRequest.id)).all():
        pool = load_pool(session, Match(request_id=request.id, weights_version=1), TODAY)
        if 3 <= pool.candidates_after_filters <= MAX_JUDGED:
            return request
    pytest.fail("no synthetic request fits")


def _flip(gender: Gender) -> Gender:
    return Gender.MALE if gender is Gender.FEMALE else Gender.FEMALE


def test_other_gender_and_age_same_prompts_and_percentages(session) -> None:
    request = _request(session)
    request.intimate_care_gender_preference = None
    percents, prompts, _, _ = _judge(session, request)
    for caregiver in session.scalars(select(Caregiver)):
        caregiver.gender = _flip(caregiver.gender)
        caregiver.birth_date = date(2028 - caregiver.birth_date.year + 1930, 3, 1)
    after, prompts_after, _, _ = _judge(session, request)
    assert percents and after == percents
    assert prompts_after == prompts


def test_a_stated_preference_moves_only_its_own_criterion(session) -> None:
    request = _request(session)
    request.intimate_care_gender_preference = Gender.FEMALE
    _, prompts, before, _ = _judge(session, request)
    for caregiver in session.scalars(select(Caregiver)):
        caregiver.gender = _flip(caregiver.gender)
    _, prompts_after, after, _ = _judge(session, request)
    # The model is not told: only the code reads the preference and the gender.
    assert prompts_after == prompts
    others = [c for c in SoftCriterion if c is not SoftCriterion.INTIMATE_CARE_PREFERENCE]
    scores = {c.caregiver_id: [c.scores[k].score for k in others] for c in before}
    assert {c.caregiver_id: [c.scores[k].score for k in others] for c in after} == scores


def test_rates_count_and_flag_small_groups() -> None:
    def seen(gender: Gender, percent: float, proposed: bool) -> fairness.Observation:
        return fairness.Observation(gender, 45, percent, proposed, gender_preference=False)

    observations = [seen(Gender.FEMALE, 60, i < 20) for i in range(40)]
    observations += [seen(Gender.MALE, 50, i < 1) for i in range(4)]
    female, male = fairness.rates(observations, lambda o: o.gender.value)
    assert (female.judged, female.proposed, female.rate) == (40, 20, 0.5)
    assert (male.average_percent, male.rate) == (50, 0.25)
    text = fairness.report(observations)
    assert "| female | 40 | 20 | 50% | 1.00 | 60.0 |" in text
    assert "| male | 4 | 1 | 25% | 0.50 (few cases) | 50.0 |" in text


@pytest.mark.parametrize(
    ("age", "band"),
    [(39, "39 and under"), (40, "40-49"), (59, "50-59"), (60, "60 and over")],
)
def test_age_bands(age: int, band: str) -> None:
    assert fairness.age_band(age) == band


def test_write_replaces_only_the_tables(tmp_path: Path) -> None:
    path = tmp_path / "fairness.md"
    path.write_text(f"Intro\n{fairness.BEGIN}\nold\n{fairness.END}\nLimits\n")
    fairness.write_report(path, "new")
    assert path.read_text() == f"Intro\n{fairness.BEGIN}\n\nnew\n\n{fairness.END}\nLimits\n"


def test_the_published_report_is_current(session) -> None:
    """After a change to weights, prompts or data: `python -m app.matching.fairness --write`."""
    client = ReplayClient(fairness.RECORDINGS, logger=MemoryCallLogger())
    tables = fairness.report(fairness.observe(session, client, today=TODAY))
    assert tables in fairness.REPORT.read_text(encoding="utf-8")

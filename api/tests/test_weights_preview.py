# ruff: noqa: F401, F811 - the fixtures imported below are also arguments
"""New weights tried on the searches already done (#109)."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.admin import weights_preview
from app.main import app
from app.matching.criteria import DEFAULT_WEIGHTS, SoftCriterion
from app.matching.filters import apply_hard_filters
from app.models import AuditLog, LlmCall, Match, MatchScore, ScoringWeights, User
from app.models.enums import Role
from app.retention import erase_caregiver
from app.security import current_user
from tests.test_match_decision import client, seeded, session
from tests.test_matching_pipeline import FakeLlm, _request_with, _run

pytestmark = pytest.mark.db

SAME = {c.value: w for c, w in DEFAULT_WEIGHTS.items()}
# Everything on what the fake judge says about experience: the order has to change.
OTHER = {c.value: 0.0 for c in SoftCriterion} | {"experience": 0.9, "habits": 0.1}


def _forget_searches(session: Session) -> None:
    session.execute(update(LlmCall).values(match_id=None))
    session.execute(update(Match).values(selected_candidate_id=None))
    session.execute(delete(Match))


@pytest.fixture
def admin(session: Session) -> Any:
    user = User(
        email=f"a-{uuid.uuid4().hex[:8]}@example.org",
        full_name="Ada Admin",
        role=Role.ADMIN,
        password_hash="x",
        totp_enabled=True,
    )
    session.add(user)
    versions = set(session.scalars(select(ScoringWeights.version)))
    active = session.scalar(select(ScoringWeights.version).where(ScoringWeights.is_active))
    session.commit()
    app.dependency_overrides[current_user] = lambda: user
    yield user
    app.dependency_overrides.clear()
    # The other modules expect the weights they found.
    session.rollback()
    _forget_searches(session)
    session.execute(delete(ScoringWeights).where(ScoringWeights.version.not_in(versions)))
    session.get_one(ScoringWeights, active).is_active = True
    session.commit()


@pytest.fixture
def match(session: Session, admin: User) -> Match:
    _forget_searches(session)
    session.commit()
    return _run(session, _request_with(session, lambda n: n > 3).id, FakeLlm())


def _preview(client: TestClient, weights: dict[str, float]) -> list[dict[str, Any]]:
    r = client.post("/admin/weights/preview", json={"weights": weights})
    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "no-store"
    return r.json()["searches"]


def test_everybody_judged_is_saved_without_reasons(session, match) -> None:
    rows = session.scalars(select(MatchScore).where(MatchScore.match_id == match.id)).all()
    assert len(rows) == min(match.candidates_after_filters, 12) > 3
    assert {c.caregiver_id for c in match.candidates} <= {r.caregiver_id for r in rows}
    for row in rows:
        assert set(row.scores) == {c.value for c in SoftCriterion}
        assert all(type(v) is int and 1 <= v <= 5 for v in row.scores.values())


def test_same_weights_no_difference(client, session, match) -> None:
    [search] = _preview(client, SAME)
    assert (search["changed"], search["only_first_three"]) == (False, False)
    assert [c["rank_before"] for c in search["caregivers"]] == [1, 2, 3]
    for shown, saved in zip(search["caregivers"], match.candidates, strict=True):
        assert shown["rank_before"] == shown["rank_after"] == saved.rank
        assert shown["percent_before"] == shown["percent_after"] == float(saved.score_percent)


def test_the_preview_is_what_happens_after_saving(client, session, match) -> None:
    counted = [select(func.count()).select_from(t) for t in (LlmCall, ScoringWeights, MatchScore)]
    before = [session.scalar(q) for q in counted]
    [search] = _preview(client, OTHER)
    assert search["changed"] is True
    assert before == [session.scalar(q) for q in counted]
    row = session.scalars(select(AuditLog).order_by(AuditLog.id.desc())).first()
    assert (row.action, row.details) == (
        "admin.weights_previewed",
        {"request_ids": [str(match.request_id)]},
    )

    assert client.put("/admin/weights", json={"weights": OTHER}).status_code == 200
    # The same scores: the fake judge looks only at the profiles.
    again = _run(session, match.request_id, FakeLlm())
    expected = [c for c in search["caregivers"] if c["rank_after"]]
    assert [(c["rank_after"], c["percent_after"]) for c in expected] == [
        (c.rank, float(c.score_percent)) for c in again.candidates
    ]


def test_who_enters_and_who_leaves(client, session, match) -> None:
    """One caregiver out of the first three gets every point of a criterion nobody else has."""
    top = {c.caregiver_id for c in match.candidates}
    rows = session.scalars(select(MatchScore).where(MatchScore.match_id == match.id)).all()
    for row in rows:
        good = row.caregiver_id in top
        row.scores = {c.value: 5 if good else 1 for c in SoftCriterion}
        row.scores = row.scores | {"habits": 1 if good else 5}
    session.commit()
    only_habits = {c.value: 0.0 for c in SoftCriterion} | {"habits": 1.0}
    [search] = _preview(client, only_habits)
    entering = [c for c in search["caregivers"] if c["rank_before"] is None]
    leaving = [c for c in search["caregivers"] if c["rank_after"] is None]
    assert len(entering) == len(leaving) == min(3, len(rows) - 3)
    assert all(c["percent_after"] == 100 and c["name"] for c in entering)
    assert all(c["percent_after"] == 0 for c in leaving)


def test_older_searches_have_only_the_first_three(client, session, match) -> None:
    session.execute(delete(MatchScore))
    session.commit()
    [search] = _preview(client, SAME)
    assert (search["changed"], search["only_first_three"]) == (False, True)
    [search] = _preview(client, OTHER)
    assert len(search["caregivers"]) == 3
    assert all(c["rank_before"] and c["rank_after"] for c in search["caregivers"])


def test_a_search_with_other_criteria_is_skipped(client, session, match) -> None:
    row = session.scalars(select(MatchScore).where(MatchScore.match_id == match.id)).first()
    row.scores = {k: v for k, v in row.scores.items() if k != "habits"}
    session.commit()
    assert _preview(client, SAME) == []


def test_the_scores_go_with_the_caregiver(client, session, match) -> None:
    top = {c.caregiver_id for c in match.candidates}
    [gone, *_] = [
        i
        for i in session.scalars(
            select(MatchScore.caregiver_id).where(MatchScore.match_id == match.id)
        )
        if i not in top
    ]
    data = client.get(f"/admin/caregivers/{gone}/personal-data").json()
    assert len(data["data"]["match_scores"]) == 1
    assert "competenze" in data["summary"]
    assert erase_caregiver(session, gone)
    session.commit()
    assert not session.scalars(select(MatchScore).where(MatchScore.caregiver_id == gone)).all()


def test_wrong_weights_and_wrong_people(client, session, admin) -> None:
    assert client.post("/admin/weights/preview", json={"weights": {}}).status_code == 422
    too_much = SAME | {"habits": 0.9}
    assert client.post("/admin/weights/preview", json={"weights": too_much}).status_code == 422
    admin.role = Role.OPERATOR
    r = client.post("/admin/weights/preview", json={"weights": SAME})
    assert r.status_code == 403

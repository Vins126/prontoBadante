# ruff: noqa: F401, F811 - the fixtures imported below are also arguments
"""Why not her? (#110)"""

import uuid
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st
from sqlalchemy import delete, func, select, update

from app.main import app
from app.matching.commitments import Commitment
from app.matching.criteria import HardFilter
from app.matching.filters import apply_hard_filters
from app.matching.why_not import checks
from app.models import AuditLog, Caregiver, CareRequest, LlmCall, Match, MatchScore
from app.models.enums import (
    AvailabilityType,
    CaregiverStatus,
    FunctionalNeed,
    Skill,
)
from tests.test_alternatives import REQ, SLOT, WEEK, _cg
from tests.test_match_decision import (
    _decline,
    _ranked,
    client,
    operator,
    outbox,
    proposed,
    seeded,
    session,
)
from tests.test_matching_pipeline import FakeLlm

REQUESTS = st.builds(
    lambda **kw: replace(REQ, **kw),
    pets_at_home=st.booleans(),
    smoking_ok=st.booleans(),
    needs_driver=st.booleans(),
    needs=st.frozensets(st.sampled_from(FunctionalNeed)),
    end_date=st.none() | st.just(date(2027, 3, 1)),
)
JOB = Commitment(AvailabilityType.HOURLY, WEEK, date(2027, 1, 1), time(9), time(11))
CAREGIVERS = st.builds(
    _cg,
    status=st.sampled_from(CaregiverStatus),
    lat=st.sampled_from([44.65, 44.92]),
    ok_with_pets=st.booleans(),
    smoker=st.booleans(),
    has_driving_license=st.booleans(),
    has_car=st.booleans(),
    skills=st.frozensets(st.sampled_from(Skill)),
    commitments=st.sampled_from([(), (JOB,)]),
    availabilities=st.sampled_from(
        [
            (),
            (SLOT,),
            (replace(SLOT, end_time=time(14)),),
            (replace(SLOT, type=AvailabilityType.LIVE_IN),),
            (replace(SLOT, max_weeks=4), SLOT),
        ]
    ),
)


@given(REQUESTS, CAREGIVERS)
def test_same_reasons_as_the_filters_of_a_search(req, cg) -> None:
    found = checks(req, cg)
    assert [c.filter for c in found] == list(HardFilter)
    failed = tuple(c.filter for c in found if not c.passed)
    assert failed == apply_hard_filters(req, [cg]).reasons(cg.id)
    assert all(c.requested_it and c.offered_it for c in found)


@pytest.mark.parametrize(
    ("status", "words"),
    [
        (CaregiverStatus.SUSPENDED, "sospesa"),
        (CaregiverStatus.BUSY, "già impegnata"),
        (CaregiverStatus.CANDIDATE, "da approvare"),
        (CaregiverStatus.REJECTED, "rifiutata"),
    ],
)
def test_a_caregiver_who_is_not_active_is_explained(status, words) -> None:
    [first, *_] = checks(REQ, _cg(status=status))
    assert (first.filter, first.passed) == (HardFilter.STATUS_ACTIVE, False)
    assert words in first.offered_it


def _ask(client, match, caregiver_id) -> dict:  # type: ignore[type-arg]
    r = client.get(f"/requests/{match.request_id}/why-not/{caregiver_id}")
    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "no-store"
    return r.json()


def _judged(session, match) -> list[uuid.UUID]:
    return list(
        session.scalars(select(MatchScore.caregiver_id).where(MatchScore.match_id == match.id))
    )


@pytest.mark.db
def test_places_of_a_search(client, session, operator, proposed) -> None:
    top = _ranked(proposed)
    first = _ask(client, proposed, top[0].caregiver_id)
    assert (first["reason"], first["place"]) == ("proposed", 1)
    assert first["percent"] == float(top[0].score_percent)

    judged = _judged(session, proposed)
    others = [i for i in judged if i not in {c.caregiver_id for c in top}]
    answers = [_ask(client, proposed, i) for i in others]
    assert all(a["reason"] == "ranked_lower" and a["judged"] == len(judged) for a in answers)
    assert sorted(a["place"] for a in answers) == list(range(4, len(judged) + 1))
    assert all(a["percent"] <= float(top[2].score_percent) for a in answers)
    assert all(c["passed"] for a in answers for c in a["checks"])


@pytest.mark.db
def test_who_was_not_compared(client, session, operator, proposed) -> None:
    top = {c.caregiver_id for c in proposed.candidates}
    other = next(i for i in _judged(session, proposed) if i not in top)
    mine = (MatchScore.match_id == proposed.id, MatchScore.caregiver_id == other)
    session.execute(delete(MatchScore).where(*mine))
    rows = len(_judged(session, proposed))
    session.execute(
        update(Match).where(Match.id == proposed.id).values(candidates_after_filters=rows + 1)
    )
    session.commit()
    assert _ask(client, proposed, other)["reason"] == "not_judged"

    # Changed after the search: nobody can say she would have passed then.
    later = datetime.now(UTC) + timedelta(minutes=1)
    session.execute(update(Caregiver).where(Caregiver.id == other).values(updated_at=later))
    session.commit()
    assert _ask(client, proposed, other)["reason"] == "not_then"

    # A search older than the saved scores knows only its first three.
    session.execute(delete(MatchScore).where(MatchScore.match_id == proposed.id))
    session.commit()
    assert _ask(client, proposed, other)["reason"] == "not_then"
    shown = _ask(client, proposed, _ranked(proposed)[1].caregiver_id)
    assert (shown["reason"], shown["place"], shown["judged"]) == ("proposed", 2, None)

    never = session.scalars(
        select(CareRequest).where(CareRequest.id.not_in(select(Match.request_id)))
    ).first()
    r = client.get(f"/requests/{never.id}/why-not/{other}").json()
    assert r["reason"] in ("not_searched", "requirements")


@pytest.mark.db
def test_a_missing_requirement_is_shown_and_audited(client, session, operator, proposed) -> None:
    calls = session.scalar(select(func.count()).select_from(LlmCall))
    top = {c.caregiver_id for c in proposed.candidates}
    other = next(i for i in _judged(session, proposed) if i not in top)
    session.execute(
        update(Caregiver).where(Caregiver.id == other).values(status=CaregiverStatus.SUSPENDED)
    )
    session.commit()
    answer = _ask(client, proposed, other)
    assert answer["reason"] == "requirements"
    [failed] = [c for c in answer["checks"] if not c["passed"]]
    assert (failed["filter"], failed["offered_it"]) == ("status_active", "sospesa da un operatore")

    row = session.scalars(select(AuditLog).order_by(AuditLog.id.desc())).first()
    assert (row.action, row.entity_id, row.details) == (
        "request.caregiver_compared",
        str(proposed.request_id),
        {"caregiver_id": str(other)},
    )
    assert calls == session.scalar(select(func.count()).select_from(LlmCall))
    session.execute(
        update(Caregiver).where(Caregiver.id == other).values(status=CaregiverStatus.ACTIVE)
    )
    session.commit()


@pytest.mark.db
def test_who_the_family_refused(client, session, operator, outbox, proposed) -> None:
    refused = _ranked(proposed)[0]
    _decline(client, proposed, refused.id)
    assert _ask(client, proposed, refused.caregiver_id)["reason"] == "declined"


@pytest.mark.db
def test_unknown_people_and_who_can_ask(client, session, operator, proposed) -> None:
    known = _ranked(proposed)[0].caregiver_id
    assert client.get(f"/requests/{uuid.uuid4()}/why-not/{known}").status_code == 404
    url = f"/requests/{proposed.request_id}/why-not"
    assert client.get(f"{url}/{uuid.uuid4()}").status_code == 404
    app.dependency_overrides.clear()
    assert client.get(f"{url}/{known}").status_code == 401

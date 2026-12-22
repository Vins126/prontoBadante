"""K2 cancel and close a request (issue #81). Needs PostgreSQL."""

import uuid
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.tokens import COOKIE as STAFF_COOKIE
from app.auth.tokens import issue_token
from app.families.service import latest_open_request_for_email
from app.families.tokens import FAMILY_COOKIE, issue_family_session
from app.main import app
from app.models import AuditLog, CareRequest, Match, ScoringWeights, User
from app.models.enums import CloseReason, MatchStatus, RequestStatus
from tests.test_requests_queue import (  # noqa: F401 (fixtures)
    clear_dependency_overrides,
    engine,
    make_request,
    session,
    staff,
)

pytestmark = pytest.mark.db

S = RequestStatus
STAFF_ALLOWED = {
    S.SUBMITTED: S.CANCELLED,
    S.IN_REVIEW: S.CANCELLED,
    S.PROPOSED: S.CLOSED,
    S.OUTCOME_SENT: S.CLOSED,
}
FAMILY_ALLOWED = {S.SUBMITTED: S.CANCELLED, S.IN_REVIEW: S.CANCELLED}


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


def _status(session: Session, request_id: uuid.UUID) -> RequestStatus:  # noqa: F811
    session.expire_all()
    stored = session.get(CareRequest, request_id)
    assert stored is not None
    return stored.status


def _closings(session: Session, request_id: uuid.UUID) -> list[AuditLog]:  # noqa: F811
    return list(
        session.scalars(
            select(AuditLog).where(
                AuditLog.entity_id == str(request_id),
                AuditLog.action.in_(["request.cancelled", "request.closed"]),
            )
        )
    )


def _as_family(client: TestClient, request_id: uuid.UUID) -> None:
    client.cookies.clear()
    client.cookies.set(FAMILY_COOKIE, issue_family_session(request_id)[0])


@pytest.mark.parametrize("status", list(S))
def test_staff_transitions(client, session, staff, status) -> None:  # noqa: F811
    req = make_request(session, status=status)
    r = client.post(f"/requests/{req.id}/close", json={"reason": "family_unreachable"})
    target = STAFF_ALLOWED.get(status)
    if target is None:
        assert r.status_code == 409
        assert _status(session, req.id) is status
        assert _closings(session, req.id) == []
        return
    assert r.status_code == 200, r.text
    assert r.json()["status"] == target.value
    assert _status(session, req.id) is target
    (row,) = _closings(session, req.id)
    assert (row.actor_kind, row.actor_user_id) == ("user", staff.id)
    assert row.action == f"request.{target.value}"
    assert row.details == {
        "reason": "family_unreachable",
        "from_status": status.value,
        "to_status": target.value,
    }


@pytest.mark.parametrize("status", list(S))
def test_family_transitions(client, session, status) -> None:  # noqa: F811
    req = make_request(session, status=status)
    other = make_request(session, status=status)
    _as_family(client, req.id)
    r = client.post("/family/request/cancel", json={"reason": "consent_withdrawn"})
    target = FAMILY_ALLOWED.get(status)
    assert r.status_code == (200 if target else 409)
    assert _status(session, req.id) is (target or status)
    rows = _closings(session, req.id)
    if target:
        assert r.json()["status_label_it"] == "Annullata"
        assert (rows[0].actor_kind, rows[0].actor_user_id) == ("family", None)
        assert rows[0].details is not None
        assert rows[0].details["reason"] == "consent_withdrawn"
    assert len(rows) == (1 if target else 0)
    # The cookie names one request: another family's is never touched.
    assert _status(session, other.id) is status


def test_access_and_reasons(client, session, staff) -> None:  # noqa: F811
    req = make_request(session)
    for reason in ("", "salute peggiorata", None):
        assert client.post(f"/requests/{req.id}/close", json={"reason": reason}).status_code == 422
    unknown = client.post(f"/requests/{uuid.uuid4()}/close", json={"reason": "duplicate"})
    assert unknown.status_code == 404

    # A staff session is not a family session, and the other way round.
    app.dependency_overrides.clear()
    client.cookies.clear()
    client.cookies.set(STAFF_COOKIE, issue_token(staff, 1, "session"))
    r = client.post("/family/request/cancel", json={"reason": "no_longer_needed"})
    assert r.status_code == 401
    _as_family(client, req.id)
    assert client.post(f"/requests/{req.id}/close", json={"reason": "duplicate"}).status_code == 401
    # Reasons that only the operator can give.
    for reason in (
        CloseReason.NO_SUITABLE_CAREGIVER,
        CloseReason.FAMILY_UNREACHABLE,
        CloseReason.DUPLICATE,
    ):
        r = client.post("/family/request/cancel", json={"reason": reason.value})
        assert r.status_code == 422
    assert _status(session, req.id) is S.SUBMITTED


@pytest.mark.parametrize("final", [S.CANCELLED, S.CLOSED])
def test_nothing_moves_after_the_end(client, session, staff, final) -> None:  # noqa: F811
    before = S.IN_REVIEW if final is S.CANCELLED else S.PROPOSED
    req = make_request(session, status=before)
    session.merge(ScoringWeights(version=1, weights={}, is_active=True))
    session.flush()
    match = Match(
        request_id=req.id,
        status=MatchStatus.COMPLETED,
        model="test",
        prompt_version="test@1",
        weights_version=1,
    )
    session.add(match)
    session.commit()
    url = f"/requests/{req.id}"
    assert client.post(f"{url}/close", json={"reason": "duplicate"}).json()["status"] == final.value

    terms = {
        "care_type": "live_in",
        "schedule": {"weekdays": [1, 2, 3], "start_time": None, "end_time": None},
        "period": {"start": req.start_date.isoformat(), "end": None},
        "private_room_available": True,
        "needs_driver": True,
        "pets_at_home": True,
        "smoking_ok": False,
    }
    attempts = [
        client.post(f"{url}/matches"),
        client.post(f"{url}/consent-confirmation"),
        client.put(f"{url}/terms", json=terms),
        client.post(f"{url}/family-contact", json={"channel": "phone"}),
        client.post(f"/matches/{match.id}/decision", json={"candidate_id": str(uuid.uuid4())}),
        client.delete(f"/matches/{match.id}/decision"),
        client.post(f"/matches/{match.id}/caregiver-ask"),
        client.post(f"/matches/{match.id}/caregiver-answer", json={"available": True}),
        client.post(f"/matches/{match.id}/send", json={"channel": "phone"}),
    ]
    assert [r.status_code for r in attempts] == [409] * len(attempts)
    assert _status(session, req.id) is final
    # No new personal link for a finished request.
    assert latest_open_request_for_email(session, req.requester.email) is None


def test_family_and_operator_at_the_same_time(session, staff) -> None:  # noqa: F811
    """One closure wins, the others see a conflict, and there is one audit row."""
    app.dependency_overrides.clear()
    req = make_request(session)
    operator = session.get(User, staff.id)
    assert operator is not None
    calls = [
        (STAFF_COOKIE, issue_token(operator, 1, "session"), f"/requests/{req.id}/close"),
        (FAMILY_COOKIE, issue_family_session(req.id)[0], "/family/request/cancel"),
    ] * 3

    def close(call: tuple[str, str, str]) -> int:
        cookie, token, url = call
        with TestClient(app) as local:
            local.cookies.set(cookie, token)
            return local.post(url, json={"reason": "no_longer_needed"}).status_code

    with ThreadPoolExecutor(max_workers=6) as pool:
        codes = sorted(pool.map(close, calls))
    assert codes == [200, 409, 409, 409, 409, 409]
    assert _status(session, req.id) is S.CANCELLED
    assert len(_closings(session, req.id)) == 1

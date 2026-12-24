# ruff: noqa: F401, F811 - the fixtures imported below are also arguments
"""The family answers a proposal from its own page, after the one-time code (#105)."""

import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_engine
from app.families.tokens import FAMILY_COOKIE, issue_family_session
from app.main import app
from app.matching.family_answer import answer_proposal
from app.matching.outcome import record_match_outcome
from app.matching.outcome_errors import MatchTransitionConflictError
from app.models import AuditLog, Caregiver, CareRequest, Match
from app.models.enums import CaregiverStatus, MatchOutcome, RequestStatus
from app.schemas.matching import OutcomeIn
from tests.test_match_decision import (
    _ranked,
    client,
    operator,
    outbox,
    proposed,
    seeded,
    session,
)

pytestmark = pytest.mark.db

PROPOSAL = "/family/request/proposal"
ANSWER = f"{PROPOSAL}/answer"


def _family(request_id: uuid.UUID, *, verified: bool = True) -> TestClient:
    token, _ = issue_family_session(request_id, otp_verified=verified)
    return TestClient(app, cookies={FAMILY_COOKIE: token})


@pytest.fixture
def sent(client, session, operator, outbox, proposed) -> Match:
    """The operator chose the first caregiver, she said yes, the family got the email."""
    url = f"/matches/{proposed.id}"
    for step, body in (
        ("decision", {"candidate_id": str(_ranked(proposed)[0].id), "note": "Nota interna"}),
        ("caregiver-answer", {"available": True}),
        ("send", {"channel": "email", "message_it": "Vi aspettiamo in sede."}),
    ):
        response = client.post(f"{url}/{step}", json=body)
        assert response.status_code == 200, response.text
    session.expire_all()
    return proposed


def _chosen(session: Session, match: Match) -> Caregiver:
    candidate = next(c for c in match.candidates if c.id == match.selected_candidate_id)
    return session.get_one(Caregiver, candidate.caregiver_id)


def test_nothing_beyond_the_status_without_the_code(session, sent) -> None:
    family = _family(sent.request_id, verified=False)
    assert family.get("/family/request").json()["status"] == "outcome_sent"
    assert family.get(PROPOSAL).status_code == 403
    assert family.post(ANSWER, json={"answer": "accepted"}).status_code == 403
    assert TestClient(app).get(PROPOSAL).status_code == 401
    assert _chosen(session, sent).first_name not in family.get("/family/request").text


def test_the_family_sees_what_the_operator_sent(session, sent, outbox) -> None:
    caregiver = _chosen(session, sent)
    response = _family(sent.request_id).get(PROPOSAL)
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["caregiver_first_name"] == caregiver.first_name
    assert body["operator_note"] == "Vi aspettiamo in sede."
    assert body["accepted_at"] is None
    assert len(body["availabilities"]) == len(caregiver.availabilities)
    assert 0 < body["cost"]["low"] <= body["cost"]["high"]
    for private in (caregiver.last_name, caregiver.phone, caregiver.email, "Nota interna"):
        assert private not in response.text
    # The email leads here.
    assert "/richiesta/stato?token=" in str(outbox[-1])


def test_a_yes_waits_for_the_operator(client, session, sent) -> None:
    family = _family(sent.request_id)
    answered = family.post(ANSWER, json={"answer": "accepted"})
    assert answered.status_code == 200 and answered.json()["status"] == "outcome_sent"
    session.expire_all()
    assert session.get_one(Match, sent.id).outcome is None
    assert _chosen(session, sent).status is CaregiverStatus.ACTIVE
    assert family.get(PROPOSAL).json()["accepted_at"]
    # One answer: a second tap, or a change of mind, goes through the operator.
    for answer in ("accepted", "declined"):
        assert family.post(ANSWER, json={"answer": answer}).status_code == 409

    assert client.get(f"/matches/{sent.id}").json()["family_accepted_at"]
    [row] = [
        r
        for r in client.get("/requests?size=100").json()["items"]
        if r["id"] == str(sent.request_id)
    ]
    assert row["family_accepted"] is True
    done = client.post(f"/matches/{sent.id}/outcome", json={"outcome": "accepted"})
    assert done.status_code == 200
    session.expire_all()
    assert session.get_one(CareRequest, sent.request_id).status is RequestStatus.PLACED
    assert _chosen(session, sent).status is CaregiverStatus.BUSY
    assert family.get(PROPOSAL).status_code == 404
    [row] = [
        r
        for r in client.get("/requests?size=100").json()["items"]
        if r["id"] == str(sent.request_id)
    ]
    assert row["family_accepted"] is False


def test_a_no_goes_back_to_the_choice(client, session, sent) -> None:
    family = _family(sent.request_id)
    refused = _chosen(session, sent).id
    assert family.post(ANSWER, json={"answer": "declined"}).json()["status"] == "proposed"
    session.expire_all()
    assert session.get_one(Match, sent.id).outcome is MatchOutcome.DECLINED
    assert family.get(PROPOSAL).status_code == 404
    match = client.get(f"/matches/{sent.id}").json()
    assert [p["caregiver_id"] for p in match["declined_caregivers"]] == [str(refused)]
    [row] = session.scalars(
        select(AuditLog).where(
            AuditLog.action == "match.outcome_recorded", AuditLog.entity_id == str(sent.id)
        )
    )
    assert (row.actor_kind, row.actor_user_id) == ("family", None)

    # The next proposal starts clean.
    other = next(c for c in _ranked(sent) if c.caregiver_id != refused)
    url = f"/matches/{sent.id}"
    client.post(f"{url}/decision", json={"candidate_id": str(other.id)})
    client.post(f"{url}/caregiver-answer", json={"available": True})
    assert client.post(f"{url}/send", json={"channel": "phone"}).status_code == 200
    body = family.get(PROPOSAL).json()
    assert (body["operator_note"], body["accepted_at"]) == (None, None)


def test_the_phone_answered_first(client, sent) -> None:
    client.post(f"/matches/{sent.id}/outcome", json={"outcome": "no_answer"})
    family = _family(sent.request_id)
    assert family.get(PROPOSAL).status_code == 200  # still waiting: the page can answer
    client.post(f"/matches/{sent.id}/outcome", json={"outcome": "accepted"})
    assert family.post(ANSWER, json={"answer": "declined"}).status_code == 409


@pytest.mark.parametrize("answer", ["accepted", "declined"])
def test_page_and_phone_at_the_same_time(session, operator, sent, answer) -> None:
    session.refresh(operator)
    session.expunge(operator)
    match_id, request_id = sent.id, sent.request_id

    def page() -> bool:
        with Session(get_engine()) as own:
            try:
                answer_proposal(own, request_id, answer)
            except MatchTransitionConflictError:
                return False
            return True

    def phone() -> bool:
        with Session(get_engine()) as own:
            body = OutcomeIn(outcome=MatchOutcome.DECLINED)
            try:
                record_match_outcome(own, match_id, body, operator)
            except MatchTransitionConflictError:
                return False
            return True

    with ThreadPoolExecutor(2) as pool:
        results = [pool.submit(page), pool.submit(phone)]
        by_page, by_phone = (item.result() for item in results)
    session.expire_all()
    match = session.get_one(Match, match_id)
    rows = session.scalars(
        select(AuditLog).where(
            AuditLog.action == "match.outcome_recorded", AuditLog.entity_id == str(sent.id)
        )
    ).all()
    # The outcome is recorded once. A page's yes is only a note the operator can overrule.
    assert len(rows) == 1 and match.outcome is MatchOutcome.DECLINED
    if answer == "declined":
        assert by_page != by_phone
    else:
        assert by_phone
        assert (match.family_accepted_at is not None) is by_page

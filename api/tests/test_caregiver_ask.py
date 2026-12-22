# ruff: noqa: F401, F811 - the fixtures imported below are also arguments
"""The caregiver says yes or no before the family is contacted (#85). Needs PostgreSQL."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.families.tokens import ASK_LIFETIME, create_ask_token, create_family_token
from app.mail import MailError
from app.main import app
from app.matching import caregiver_ask
from app.matching.caregiver_ask import NEED_SKILLS
from app.models import (
    AuditLog,
    Caregiver,
    CareRecipient,
    CareRequest,
    Match,
    Municipality,
    Requester,
)
from app.models.enums import CaregiverStatus, FunctionalNeed, RequestStatus, Role
from app.routers import proposals
from app.security import current_user
from tests.test_match_decision import (
    _ranked,
    _run_again,
    client,
    operator,
    proposed,
    seeded,
    session,
)
from tests.test_matching_pipeline import FakeLlm, _request_with, _run

pytestmark = pytest.mark.db


@pytest.fixture
def outbox(monkeypatch) -> list[tuple[str, str, str]]:
    sent: list[tuple[str, str, str]] = []
    monkeypatch.setattr(caregiver_ask, "send_email", lambda to, s, b: sent.append((to, s, b)))
    monkeypatch.setattr(proposals.rate_limiter, "limit", 10_000)
    return sent


def _choose(client: TestClient, match: Match, rank: int = 0) -> str:
    url = f"/matches/{match.id}"
    r = client.post(f"{url}/decision", json={"candidate_id": str(_ranked(match)[rank].id)})
    assert r.status_code == 200, r.text
    return url


def _token(email: tuple[str, str, str]) -> str:
    link = next(line for line in email[2].splitlines() if "/proposta#" in line)
    return link.split("#")[1]


def test_yes_by_email_then_the_proposal_can_be_sent(client, session, operator, outbox, proposed):
    url = _choose(client, proposed)
    assert client.post(f"{url}/send", json={"channel": "phone"}).status_code == 409
    r = client.post(f"{url}/caregiver-ask")
    assert r.status_code == 200 and r.json()["caregiver_asked_at"]
    assert client.post(f"{url}/send", json={"channel": "phone"}).status_code == 409

    caregiver = session.get(Caregiver, _ranked(proposed)[0].caregiver_id)
    [(to, _, _)] = outbox
    assert to == caregiver.email
    token = _token(outbox[0])
    assert client.post("/proposal/view", json={"token": token}).status_code == 200
    assert client.post("/proposal/view", json={"token": token}).status_code == 200  # no answer yet
    r = client.post("/proposal/answer", json={"token": token, "available": True})
    assert r.status_code == 204, r.text

    # One answer per link, whatever it says.
    for available in (True, False):
        r = client.post("/proposal/answer", json={"token": token, "available": available})
        assert r.status_code == 409
    assert client.post("/proposal/view", json={"token": token}).status_code == 409
    body = client.get(url).json()
    assert body["caregiver_confirmed_at"] and body["caregiver_asked_at"] is None
    assert client.post(f"{url}/caregiver-ask").status_code == 409  # already said yes
    assert client.post(f"{url}/send", json={"channel": "phone"}).status_code == 200
    assert client.post(f"{url}/caregiver-answer", json={"available": False}).status_code == 409

    row = session.scalar(
        select(AuditLog).where(
            AuditLog.action == "match.caregiver_answered", AuditLog.entity_id == str(proposed.id)
        )
    )
    assert row.actor_kind == "caregiver" and row.actor_user_id is None
    assert row.details["available"] is True


@pytest.mark.parametrize("by_email", [True, False])
def test_no_returns_the_operator_to_the_choice(
    client, session, operator, outbox, proposed, by_email
):
    url = _choose(client, proposed)
    if by_email:
        client.post(f"{url}/caregiver-ask")
        r = client.post("/proposal/answer", json={"token": _token(outbox[0]), "available": False})
        assert r.status_code == 204
    else:
        r = client.post(f"{url}/caregiver-answer", json={"available": False})
        assert r.status_code == 200
    body = client.get(url).json()
    first = _ranked(proposed)[0].caregiver_id
    assert body["selected_candidate_id"] is None and body["caregiver_confirmed_at"] is None
    assert [c["caregiver_id"] for c in body["unavailable_caregivers"]] == [str(first)]
    assert body["declined_caregivers"] == []

    _choose(client, proposed, 1)
    assert client.post(f"{url}/send", json={"channel": "phone"}).status_code == 409
    # She changes her mind: chosen again, a yes replaces the no.
    assert client.delete(f"{url}/decision").json()["selected_candidate_id"] is None
    _choose(client, proposed, 0)
    body = client.post(f"{url}/caregiver-answer", json={"available": True}).json()
    assert body["unavailable_caregivers"] == []


def test_the_link_says_nothing_about_the_family(client, session, operator, outbox, proposed):
    url = _choose(client, proposed)
    client.post(f"{url}/caregiver-ask")
    page = client.post("/proposal/view", json={"token": _token(outbox[0])})
    assert set(page.json()) == {
        "care_type", "weekdays", "start_time", "end_time", "start_date", "end_date",
        "municipality_name", "distance_km", "skills", "needs_driver", "private_room_available",
    }  # fmt: skip
    request = session.get(CareRequest, proposed.request_id)
    recipient = session.get(CareRecipient, request.care_recipient_id)
    requester = session.get(Requester, request.requester_id)
    town = session.get(Municipality, recipient.municipality_code)
    assert page.json()["municipality_name"] == town.name
    text = page.text + outbox[0][1] + outbox[0][2]
    secrets = [requester.first_name, requester.last_name, requester.email, requester.phone]
    secrets += [recipient.first_name, str(request.id), request.free_text]
    for secret in secrets:
        assert not secret or secret not in text
    assert town.name not in outbox[0][2]  # the email itself only carries the link


def test_every_need_has_a_skill():
    assert set(NEED_SKILLS) == set(FunctionalNeed)


def test_bad_expired_and_replaced_links(client, session, operator, outbox, proposed):
    url = _choose(client, proposed)
    client.post(f"{url}/caregiver-ask")
    old = _token(outbox[0])
    client.post(f"{url}/caregiver-ask")
    new = _token(outbox[1])
    session.expire_all()
    ask_id = session.get(Match, proposed.id).ask_id
    late = create_ask_token(
        proposed.id, ask_id, now=datetime.now(UTC) - ASK_LIFETIME - timedelta(minutes=1)
    )
    cases = {
        old: 409,
        create_ask_token(proposed.id, uuid.uuid4()): 409,
        create_ask_token(uuid.uuid4(), ask_id): 409,
        late: 401,
        new[:-2] + "xx": 401,
        create_family_token(proposed.request_id): 401,
        "x": 401,
    }
    for token, status in cases.items():
        assert client.post("/proposal/view", json={"token": token}).status_code == status
        r = client.post("/proposal/answer", json={"token": token, "available": True})
        assert r.status_code == status
        assert token == "x" or token not in r.text
    # A caregiver's link opens no family page.
    assert client.post("/family/session", json={"token": new}).status_code == 401
    assert client.post("/proposal/view", json={"token": new}).status_code == 200


def test_link_stops_when_the_operator_changes_idea_or_the_request_changes(
    client, session, operator, outbox, proposed
):
    url = _choose(client, proposed)
    client.post(f"{url}/caregiver-ask")
    assert client.delete(f"{url}/decision").status_code == 200
    assert client.delete(f"{url}/decision").status_code == 409
    r = client.post("/proposal/view", json={"token": _token(outbox[0])})
    assert r.status_code == 409

    _choose(client, proposed)
    client.post(f"{url}/caregiver-answer", json={"available": True})
    request = session.get(CareRequest, proposed.request_id)
    recipient = session.get(CareRecipient, request.care_recipient_id)
    terms = {
        "care_type": "live_in",
        "schedule": {"weekdays": [1, 2, 3], "start_time": None, "end_time": None},
        "period": {"start": request.start_date.isoformat(), "end": None},
        "private_room_available": True,
        "needs_driver": not request.needs_driver,
        "pets_at_home": not recipient.pets_at_home,
        "smoking_ok": recipient.smoking_ok,
    }
    assert client.put(f"/requests/{request.id}/terms", json=terms).status_code == 200
    # Her yes was to the old days: a new search does not bring it back.
    session.expire_all()
    session.get(CareRequest, proposed.request_id).status = RequestStatus.PROPOSED
    session.commit()
    assert client.get(url).json()["caregiver_confirmed_at"] is None
    assert client.post(f"{url}/send", json={"channel": "phone"}).status_code == 409


def _other_match_with(session: Session, caregiver_id: uuid.UUID, not_request: uuid.UUID) -> Match:
    """A match of another request, with the same caregiver as its first candidate."""
    request = _request_with(session, lambda n: n >= 3)
    assert request.id != not_request
    match = _run(session, request.id, FakeLlm())
    session.expire_all()
    match = session.get(Match, match.id)
    if caregiver_id not in {c.caregiver_id for c in match.candidates}:
        _ranked(match)[0].caregiver_id = caregiver_id
        session.commit()
    return match


def _candidate_of(match: Match, caregiver_id: uuid.UUID) -> str:
    return str(next(c.id for c in match.candidates if c.caregiver_id == caregiver_id))


def test_two_operators_choose_the_same_caregiver(client, session, operator, outbox, proposed):
    caregiver_id = _ranked(proposed)[0].caregiver_id
    other = _other_match_with(session, caregiver_id, proposed.request_id)
    choices = [(m.id, _candidate_of(m, caregiver_id)) for m in (proposed, other)]
    session.refresh(operator)
    session.expunge(operator)  # both threads read it: a session serves one thread only
    session.rollback()  # no lock held by the test

    def choose(choice: tuple[uuid.UUID, str]) -> tuple[int, str]:
        with TestClient(app) as own:
            r = own.post(f"/matches/{choice[0]}/decision", json={"candidate_id": choice[1]})
        return r.status_code, r.text

    with ThreadPoolExecutor(2) as pool:
        answers = sorted(pool.map(choose, choices))
    assert [status for status, _ in answers] == [200, 409]
    assert caregiver_ask.RESERVED in answers[1][1]

    # Free again as soon as the first operator changes idea.
    session.expire_all()
    winner, loser = choices
    if session.get(Match, winner[0]).selected_candidate_id is None:
        winner, loser = loser, winner
    assert client.delete(f"/matches/{winner[0]}/decision").status_code == 200
    assert choose(loser)[0] == 200


def test_reserved_until_the_family_answers(client, session, operator, outbox, proposed):
    caregiver_id = _ranked(proposed)[0].caregiver_id
    other = _other_match_with(session, caregiver_id, proposed.request_id)
    choice = {"candidate_id": _candidate_of(other, caregiver_id)}
    url = _choose(client, proposed)
    client.post(f"{url}/caregiver-answer", json={"available": True})
    client.post(f"{url}/send", json={"channel": "phone"})
    assert client.post(f"/matches/{other.id}/decision", json=choice).status_code == 409
    client.post(f"{url}/outcome", json={"outcome": "no_answer"})
    assert client.post(f"/matches/{other.id}/decision", json=choice).status_code == 409
    client.post(f"{url}/outcome", json={"outcome": "declined"})
    assert client.post(f"/matches/{other.id}/decision", json=choice).status_code == 200


def test_a_replaced_choice_does_not_reserve(client, session, operator, outbox, proposed):
    caregiver_id = _ranked(proposed)[0].caregiver_id
    other = _other_match_with(session, caregiver_id, proposed.request_id)
    url = _choose(client, proposed)
    client.post(f"{url}/caregiver-answer", json={"available": True})
    # A new run of the same request, where the operator prefers someone else.
    again = _run_again(session, proposed)
    second = next(c for c in _ranked(again) if c.caregiver_id != caregiver_id)
    client.post(f"/matches/{again.id}/decision", json={"candidate_id": str(second.id)})
    choice = {"candidate_id": _candidate_of(other, caregiver_id)}
    assert client.post(f"/matches/{other.id}/decision", json=choice).status_code == 200
    # Going back to the old run cannot take her from the other request.
    assert client.post(f"{url}/send", json={"channel": "phone"}).status_code == 409


def test_mail_failure_keeps_the_previous_link(
    client, session, operator, outbox, proposed, monkeypatch
):
    url = _choose(client, proposed)
    client.post(f"{url}/caregiver-ask")

    def broken(to: str, subject: str, body: str) -> None:
        raise MailError("smtp down")

    monkeypatch.setattr(caregiver_ask, "send_email", broken)
    assert client.post(f"{url}/caregiver-ask").status_code == 503
    assert client.post("/proposal/view", json={"token": _token(outbox[0])}).status_code == 200


def test_suspended_caregiver_cannot_say_yes(client, session, operator, outbox, proposed):
    url = _choose(client, proposed)
    client.post(f"{url}/caregiver-ask")
    caregiver = session.get(Caregiver, _ranked(proposed)[0].caregiver_id)
    caregiver.status = CaregiverStatus.SUSPENDED
    session.commit()
    answer = {"token": _token(outbox[0]), "available": True}
    assert client.post("/proposal/answer", json=answer).status_code == 409
    assert client.post("/proposal/answer", json=answer | {"available": False}).status_code == 204


def test_staff_steps_need_staff(client, as_role, proposed):
    as_role(Role.CAREGIVER)
    url = f"/matches/{proposed.id}"
    assert client.post(f"{url}/caregiver-ask").status_code == 403
    assert client.post(f"{url}/caregiver-answer", json={"available": True}).status_code == 403
    assert client.delete(f"{url}/decision").status_code == 403
    app.dependency_overrides.pop(current_user)


def test_public_endpoints_are_rate_limited(client, monkeypatch):
    monkeypatch.setattr(proposals, "rate_limiter", proposals.SlidingWindowRateLimiter(limit=2))
    codes = [client.post("/proposal/view", json={"token": "x"}).status_code for _ in range(3)]
    assert codes == [401, 401, 429]

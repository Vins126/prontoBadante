"""E3 decision, send, outcome and follow-up (docs/specs/E3-match-card.md).

Needs PostgreSQL. Matches come from the real D3 pipeline with the deterministic fake LLM of
`test_matching_pipeline`, so the candidates and the states are the real ones.
"""

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from alembic import command
from alembic.config import Config
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from app.db import get_engine
from app.mail import MailError
from app.main import app
from app.matching import outcome
from app.matching.commitments import commitments_of
from app.matching.declined import declined_caregivers
from app.models import AuditLog, Caregiver, CareRecipient, CareRequest, Match, User
from app.models.enums import (
    AvailabilityType,
    CaregiverStatus,
    MatchOutcome,
    MatchStatus,
    RequestStatus,
    Role,
)
from app.security import current_user
from app.synthetic.generate import _municipalities, generate
from app.synthetic.load import load_all
from tests.test_matching_pipeline import FakeLlm, _request_with, _run

pytestmark = pytest.mark.db

API_ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module", autouse=True)
def seeded() -> Iterator[None]:
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_ROOT / "migrations"))
    command.upgrade(cfg, "head")
    load_all(generate(42, 200, 30), _municipalities(), now=datetime.now(UTC))
    yield


@pytest.fixture
def session() -> Iterator[Session]:
    with Session(get_engine()) as s:
        yield s
        s.rollback()


@pytest.fixture
def operator(session: Session) -> Iterator[User]:
    """A real operator row (audit rows reference it) used for every request."""
    user = User(
        id=uuid.uuid4(),
        email=f"op-{uuid.uuid4().hex[:8]}@example.org",
        full_name="Operatrice Prova",
        role=Role.OPERATOR,
        password_hash=PasswordHasher().hash("x" * 12),
        totp_enabled=True,
        is_active=True,
    )
    session.add(user)
    session.commit()
    app.dependency_overrides[current_user] = lambda: user
    yield user
    app.dependency_overrides.clear()


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def outbox(monkeypatch) -> list[tuple[str, str, str]]:  # type: ignore[no-untyped-def]
    sent: list[tuple[str, str, str]] = []
    monkeypatch.setattr(outcome, "send_email", lambda to, s, b: sent.append((to, s, b)))
    return sent


@pytest.fixture
def proposed(session: Session) -> Match:
    """A completed match with three candidates; its request is `proposed`."""
    # Choices left by the other tests would reserve the same caregivers.
    session.execute(update(Match).values(selected_candidate_id=None))
    session.commit()
    request = _request_with(session, lambda n: n >= 3)
    match = _run(session, request.id, FakeLlm())
    session.expire_all()
    match = session.get(Match, match.id)
    assert match is not None and match.status is MatchStatus.COMPLETED
    assert len(match.candidates) == 3
    return match


def _says_yes(client: TestClient, url: str) -> None:
    """The caregiver agrees on the phone, so the proposal can be sent."""
    r = client.post(f"{url}/caregiver-answer", json={"available": True})
    assert r.status_code == 200, r.text


def _ranked(match: Match) -> list:  # type: ignore[type-arg]
    return sorted(match.candidates, key=lambda c: c.rank)


def _state(session: Session, match: Match) -> tuple[RequestStatus, CaregiverStatus | None]:
    session.expire_all()
    fresh = session.get(Match, match.id)
    assert fresh is not None
    request = session.get(CareRequest, fresh.request_id)
    assert request is not None
    chosen = next((c for c in fresh.candidates if c.id == fresh.selected_candidate_id), None)
    caregiver = session.get(Caregiver, chosen.caregiver_id) if chosen else None
    return request.status, caregiver.status if caregiver else None


def _is_placed(session: Session, match: Match) -> bool:
    """The family has her and her hours are taken; `busy` or not: test_commitments.py."""
    request_status, caregiver_status = _state(session, match)
    assert caregiver_status in (CaregiverStatus.ACTIVE, CaregiverStatus.BUSY)
    chosen = next(c for c in match.candidates if c.id == match.selected_candidate_id)
    taken = commitments_of(session, [chosen.caregiver_id])
    return request_status is RequestStatus.PLACED and len(taken[chosen.caregiver_id]) == 1


def _actions(session: Session, match: Match) -> list[str]:
    rows = session.scalars(
        select(AuditLog.action).where(AuditLog.entity_id == str(match.id)).order_by(AuditLog.id)
    )
    return list(rows)


def test_full_flow_decide_email_accept_and_end(client, session, operator, outbox, proposed):
    first = _ranked(proposed)[0]
    url = f"/matches/{proposed.id}"

    r = client.post(f"{url}/decision", json={"candidate_id": str(first.id), "note": "Chiamata"})
    assert r.status_code == 200, r.text
    assert r.json()["selected_candidate_id"] == str(first.id)
    assert _state(session, proposed) == (RequestStatus.PROPOSED, CaregiverStatus.ACTIVE)

    _says_yes(client, url)
    r = client.post(f"{url}/send", json={"channel": "email"})
    assert r.status_code == 200, r.text
    assert r.json()["sent_channel"] == "email" and r.json()["sent_at"]
    assert len(outbox) == 1
    assert _state(session, proposed) == (RequestStatus.OUTCOME_SENT, CaregiverStatus.ACTIVE)

    r = client.post(f"{url}/outcome", json={"outcome": "accepted"})
    assert r.status_code == 200, r.text
    assert _is_placed(session, proposed)

    r = client.post(f"{url}/follow-up", json={"status": "ended"})
    assert r.status_code == 200, r.text
    assert _state(session, proposed) == (RequestStatus.CLOSED, CaregiverStatus.ACTIVE)

    assert _actions(session, proposed) == [
        "match.decided",
        "match.caregiver_answered",
        "match.sent",
        "match.outcome_recorded",
        "match.follow_up_recorded",
    ]
    rows = session.scalars(select(AuditLog).where(AuditLog.entity_id == str(proposed.id)))
    for row in rows:
        assert row.actor_user_id == operator.id
        assert "Chiamata" not in str(row.details)  # free text never in the audit log


def test_email_has_only_the_chosen_first_name_availability_and_note(
    client, session, operator, outbox, proposed
):
    ranked = _ranked(proposed)
    chosen = ranked[1]
    note = "La chiamiamo domani mattina."
    client.post(
        f"/matches/{proposed.id}/decision", json={"candidate_id": str(chosen.id), "note": note}
    )
    _says_yes(client, f"/matches/{proposed.id}")
    assert client.post(f"/matches/{proposed.id}/send", json={"channel": "email"}).status_code == 200

    [(to, subject, body)] = outbox
    request = session.scalar(
        select(CareRequest)
        .where(CareRequest.id == proposed.request_id)
        .options(selectinload(CareRequest.care_recipient).selectinload(CareRecipient.requester))
    )
    assert request is not None
    assert to == request.care_recipient.requester.email
    caregivers = {c.id: session.get(Caregiver, c.caregiver_id) for c in ranked}
    picked = caregivers[chosen.id]
    assert picked is not None
    assert picked.first_name in body and note in body
    assert "Disponibilità" in body
    # Nothing about the caregiver beyond the first name, nothing about the others.
    for secret in (picked.last_name, picked.email, picked.phone):
        assert secret not in body
    for other in (c for c in ranked if c.id != chosen.id):
        cg = caregivers[other.id]
        assert cg is not None
        if cg.first_name != picked.first_name:
            assert cg.first_name not in body
        assert cg.last_name not in body
    # No health data or other details of the person cared for.
    recipient = request.care_recipient
    assert recipient.first_name not in body
    assert str(recipient.birth_year) not in body
    for need in recipient.functional_needs:
        assert str(need) not in body
    if request.free_text:
        assert request.free_text not in body
    assert "%" not in body  # no scores
    assert subject.startswith("prontoBadante")


def test_phone_records_the_call_without_email(client, session, operator, outbox, proposed):
    first = _ranked(proposed)[0]
    client.post(f"/matches/{proposed.id}/decision", json={"candidate_id": str(first.id)})
    _says_yes(client, f"/matches/{proposed.id}")
    r = client.post(f"/matches/{proposed.id}/send", json={"channel": "phone"})
    assert r.status_code == 200
    assert r.json()["sent_channel"] == "phone"
    assert outbox == []
    assert _state(session, proposed)[0] is RequestStatus.OUTCOME_SENT


def test_declined_goes_back_to_proposed_and_no_answer_waits(
    client, session, operator, outbox, proposed
):
    first = _ranked(proposed)[0]
    url = f"/matches/{proposed.id}"
    client.post(f"{url}/decision", json={"candidate_id": str(first.id)})
    _says_yes(client, url)
    client.post(f"{url}/send", json={"channel": "phone"})
    r = client.post(f"{url}/outcome", json={"outcome": "declined"})
    assert r.status_code == 200
    assert r.json()["outcome"] == "declined"
    assert _state(session, proposed) == (RequestStatus.PROPOSED, CaregiverStatus.ACTIVE)
    # A declined match has no placement: no follow-up.
    assert client.post(f"{url}/follow-up", json={"status": "going_well"}).status_code == 409

    # The operator picks another of the three (not the declined one) and sends it.
    second = _ranked(proposed)[1]
    assert client.post(f"{url}/decision", json={"candidate_id": str(first.id)}).status_code == 409
    r = client.post(f"{url}/decision", json={"candidate_id": str(second.id)})
    assert r.status_code == 200
    assert r.json()["outcome"] is None and r.json()["sent_at"] is None
    _says_yes(client, url)
    assert client.post(f"{url}/send", json={"channel": "phone"}).status_code == 200
    assert _state(session, proposed)[0] is RequestStatus.OUTCOME_SENT


def test_placement_can_end_after_an_earlier_check(
    client, session, operator, outbox, proposed
) -> None:
    url = f"/matches/{proposed.id}"
    first = _ranked(proposed)[0]
    client.post(f"{url}/decision", json={"candidate_id": str(first.id)})
    _says_yes(client, url)
    client.post(f"{url}/send", json={"channel": "phone"})
    client.post(f"{url}/outcome", json={"outcome": "accepted"})

    for check in ("going_well", "issues"):
        r = client.post(f"{url}/follow-up", json={"status": check})
        assert r.status_code == 200, r.text
        assert r.json()["follow_up_status"] == check
        assert _is_placed(session, proposed)

    assert client.post(f"{url}/follow-up", json={"status": "ended"}).status_code == 200
    assert _state(session, proposed) == (RequestStatus.CLOSED, CaregiverStatus.ACTIVE)
    # "ended" is final.
    assert client.post(f"{url}/follow-up", json={"status": "going_well"}).status_code == 409
    assert _state(session, proposed) == (RequestStatus.CLOSED, CaregiverStatus.ACTIVE)


def test_no_answer_keeps_the_request_waiting(client, session, operator, outbox, proposed):
    first = _ranked(proposed)[0]
    url = f"/matches/{proposed.id}"
    client.post(f"{url}/decision", json={"candidate_id": str(first.id)})
    _says_yes(client, url)
    client.post(f"{url}/send", json={"channel": "phone"})
    assert client.post(f"{url}/outcome", json={"outcome": "no_answer"}).status_code == 200
    assert _state(session, proposed) == (RequestStatus.OUTCOME_SENT, CaregiverStatus.ACTIVE)
    assert MatchOutcome.NO_ANSWER.value == "no_answer"
    # The family answers later.
    assert client.post(f"{url}/outcome", json={"outcome": "no_answer"}).status_code == 200
    assert client.post(f"{url}/outcome", json={"outcome": "accepted"}).status_code == 200
    assert _is_placed(session, proposed)
    assert client.post(f"{url}/outcome", json={"outcome": "declined"}).status_code == 409


def test_steps_out_of_order_are_409(client, session, operator, outbox, proposed):
    first, second = _ranked(proposed)[:2]
    url = f"/matches/{proposed.id}"
    assert client.post(f"{url}/send", json={"channel": "email"}).status_code == 409
    assert client.post(f"{url}/outcome", json={"outcome": "accepted"}).status_code == 409
    assert client.post(f"{url}/follow-up", json={"status": "going_well"}).status_code == 409
    assert client.post(f"{url}/decision", json={"candidate_id": str(first.id)}).status_code == 200
    # One decision per match.
    assert client.post(f"{url}/decision", json={"candidate_id": str(second.id)}).status_code == 409
    assert client.post(f"{url}/outcome", json={"outcome": "accepted"}).status_code == 409
    # The caregiver comes first (#85).
    assert client.post(f"{url}/send", json={"channel": "phone"}).status_code == 409
    _says_yes(client, url)
    assert client.post(f"{url}/send", json={"channel": "phone"}).status_code == 200
    assert client.post(f"{url}/send", json={"channel": "phone"}).status_code == 409
    assert client.post(f"{url}/follow-up", json={"status": "going_well"}).status_code == 409
    assert outbox == []


def test_unknown_match_or_foreign_candidate_is_404(client, session, operator, proposed):
    first = _ranked(proposed)[0]
    other = _request_with(session, lambda n: n >= 3)
    other_match = _run(session, other.id, FakeLlm())
    session.expire_all()
    foreign = _ranked(session.get(Match, other_match.id))[0]  # type: ignore[arg-type]

    r = client.post(f"/matches/{uuid.uuid4()}/decision", json={"candidate_id": str(first.id)})
    assert r.status_code == 404
    r = client.post(f"/matches/{proposed.id}/decision", json={"candidate_id": str(foreign.id)})
    assert r.status_code == 404
    assert _state(session, proposed)[0] is RequestStatus.PROPOSED


def test_match_not_completed_is_409(client, session, operator, proposed):
    proposed.status = MatchStatus.RUNNING
    session.commit()
    first = _ranked(proposed)[0]
    r = client.post(f"/matches/{proposed.id}/decision", json={"candidate_id": str(first.id)})
    assert r.status_code == 409


@pytest.mark.parametrize("status", [CaregiverStatus.SUSPENDED, CaregiverStatus.REJECTED])
def test_caregiver_no_longer_active_cannot_be_chosen_or_sent(
    client, session, operator, outbox, proposed, status
):
    first, second = _ranked(proposed)[:2]
    caregiver = session.get(Caregiver, first.caregiver_id)
    assert caregiver is not None
    caregiver.status = status
    session.commit()
    url = f"/matches/{proposed.id}"
    assert client.post(f"{url}/decision", json={"candidate_id": str(first.id)}).status_code == 409

    # Suspended after the decision: the proposal is not sent.
    assert client.post(f"{url}/decision", json={"candidate_id": str(second.id)}).status_code == 200
    _says_yes(client, url)
    other = session.get(Caregiver, second.caregiver_id)
    assert other is not None
    other.status = status
    session.commit()
    assert client.post(f"{url}/send", json={"channel": "email"}).status_code == 409
    assert outbox == []
    assert _state(session, proposed)[0] is RequestStatus.PROPOSED


def test_mail_failure_is_503_and_changes_nothing(client, session, operator, monkeypatch, proposed):
    def broken(to: str, subject: str, body: str) -> None:
        raise MailError("smtp down")

    monkeypatch.setattr(outcome, "send_email", broken)
    first = _ranked(proposed)[0]
    url = f"/matches/{proposed.id}"
    client.post(f"{url}/decision", json={"candidate_id": str(first.id)})
    _says_yes(client, url)
    r = client.post(f"{url}/send", json={"channel": "email"})
    assert r.status_code == 503
    session.expire_all()
    fresh = session.get(Match, proposed.id)
    assert fresh is not None and fresh.sent_at is None
    assert _state(session, proposed)[0] is RequestStatus.PROPOSED


def test_nul_in_note_is_422(client, session, operator, proposed):
    first = _ranked(proposed)[0]
    r = client.post(
        f"/matches/{proposed.id}/decision",
        json={"candidate_id": str(first.id), "note": "ciao\x00"},
    )
    assert r.status_code == 422
    assert "ciao" not in r.text


def test_endpoints_are_staff_only(client, as_role, proposed):
    as_role(Role.CAREGIVER)
    first = _ranked(proposed)[0]
    url = f"/matches/{proposed.id}"
    assert client.post(f"{url}/decision", json={"candidate_id": str(first.id)}).status_code == 403
    assert client.post(f"{url}/send", json={"channel": "phone"}).status_code == 403
    assert client.post(f"{url}/outcome", json={"outcome": "accepted"}).status_code == 403
    assert client.post(f"{url}/follow-up", json={"status": "going_well"}).status_code == 403


@pytest.mark.parametrize("reply_to", ["", "servizio@example.org"])
def test_email_invites_to_reply_only_when_someone_reads_the_replies(monkeypatch, reply_to) -> None:
    from app.config import Settings
    from app.matching import outcome

    monkeypatch.setattr(outcome, "get_settings", lambda: Settings(mail_reply_to=reply_to))
    _, body = outcome.render_proposal_email(
        requester_first_name="Ada",
        caregiver_first_name="Ana",
        availabilities=[],
        operator_note=None,
        page_url="http://localhost:3000/richiesta/stato?token=x",
    )
    assert ("rispondi a questa email" in body) is bool(reply_to)
    assert "contatta il nostro servizio" in body


def _decline(client: TestClient, match: Match, candidate_id: uuid.UUID) -> None:
    url = f"/matches/{match.id}"
    for step, body in (
        ("decision", {"candidate_id": str(candidate_id)}),
        ("caregiver-answer", {"available": True}),
        ("send", {"channel": "phone"}),
        ("outcome", {"outcome": "declined"}),
    ):
        r = client.post(f"{url}/{step}", json=body)
        assert r.status_code == 200, r.text


def test_declined_caregivers_are_not_proposed_again(client, session, operator, outbox, proposed):
    first, second, third = _ranked(proposed)
    kept_before = proposed.candidates_after_filters
    # Chosen in another run, not sent yet.
    other = _run_again(session, proposed)
    same = next(c for c in other.candidates if c.caregiver_id == first.caregiver_id)
    r = client.post(f"/matches/{other.id}/decision", json={"candidate_id": str(same.id)})
    assert r.status_code == 200

    _decline(client, proposed, first.id)
    assert client.post(f"/matches/{other.id}/send", json={"channel": "phone"}).status_code == 409
    _decline(client, proposed, second.id)  # clears the first answer on the match row

    # The first one stays refused, although the match now remembers only the second.
    r = client.post(f"/matches/{proposed.id}/decision", json={"candidate_id": str(first.id)})
    assert r.status_code == 409

    declined = {first.caregiver_id, second.caregiver_id}
    again = _run_again(session, proposed)
    assert not declined & {c.caregiver_id for c in again.candidates}
    assert third.caregiver_id in {c.caregiver_id for c in again.candidates}
    assert again.candidates_after_filters == kept_before - 2
    body = client.get(f"/matches/{again.id}").json()
    assert {c["caregiver_id"] for c in body["declined_caregivers"]} == {str(i) for i in declined}
    assert all(c["caregiver_display_name"] != "?" for c in body["declined_caregivers"])
    alternatives = client.get(f"/requests/{proposed.request_id}/alternatives").json()
    assert alternatives["matching_now"] == kept_before - 2

    # Other families are not affected.
    assert declined_caregivers(session, uuid.uuid4()) == frozenset()


def _run_again(session: Session, match: Match) -> Match:
    run = _run(session, match.request_id, FakeLlm())
    session.expire_all()
    return session.get_one(Match, run.id)


@pytest.mark.parametrize(
    ("care_type", "room", "missing"),
    [
        (AvailabilityType.LIVE_IN, False, True),
        (AvailabilityType.LIVE_IN, True, False),
        (AvailabilityType.DAY, None, False),
    ],
)
def test_missing_private_room_is_flagged(
    client, session, operator, proposed, care_type, room, missing
):
    request = session.get_one(CareRequest, proposed.request_id)
    request.care_type = care_type
    request.private_room_available = room
    session.commit()
    assert client.get(f"/matches/{proposed.id}").json()["missing_private_room"] is missing


def test_outcome_note_is_saved_and_stays_out_of_the_audit(
    client, session, operator, outbox, proposed
):
    first, second, _ = _ranked(proposed)
    url = f"/matches/{proposed.id}"
    client.post(f"{url}/decision", json={"candidate_id": str(first.id)})
    _says_yes(client, url)
    client.post(f"{url}/send", json={"channel": "phone"})
    note = "Richiamare lunedì, vogliono parlarne in famiglia"
    r = client.post(f"{url}/outcome", json={"outcome": "no_answer", "note": f"  {note} "})
    assert r.status_code == 200 and r.json()["outcome_note"] == note
    assert client.get(url).json()["outcome_note"] == note

    declined = "Preferiscono una persona più vicina"
    r = client.post(f"{url}/outcome", json={"outcome": "declined", "note": declined})
    assert r.json()["outcome_note"] == declined
    # Still readable while the operator picks another caregiver.
    r = client.post(f"{url}/decision", json={"candidate_id": str(second.id)})
    assert r.json()["outcome"] is None and r.json()["outcome_note"] == declined

    _says_yes(client, url)
    client.post(f"{url}/send", json={"channel": "phone"})
    assert (
        client.post(f"{url}/outcome", json={"outcome": "accepted"}).json()["outcome_note"] is None
    )
    details = session.scalars(
        select(AuditLog.details).where(AuditLog.entity_id == str(proposed.id))
    )
    assert not any(text in str(d) for d in details for text in (note, declined))


def test_opening_a_match_is_audited_and_polling_is_not(client, session, operator, proposed):
    def views() -> list[AuditLog]:
        query = select(AuditLog).where(AuditLog.action == "match.viewed").order_by(AuditLog.id)
        return list(session.scalars(query))

    before = len(views())
    for status in (MatchStatus.QUEUED, MatchStatus.RUNNING, MatchStatus.FAILED):
        proposed.status = status
        session.commit()
        assert client.get(f"/matches/{proposed.id}").status_code == 200
    assert client.get(f"/matches/{uuid.uuid4()}").status_code == 404
    assert len(views()) == before

    proposed.status = MatchStatus.COMPLETED
    session.commit()
    r = client.get(f"/matches/{proposed.id}")
    assert r.headers["cache-control"] == "no-store"
    row = views()[-1]
    assert len(views()) == before + 1
    assert (row.actor_user_id, row.entity_id) == (operator.id, str(proposed.id))
    assert row.details == {"request_id": str(proposed.request_id)}


def test_the_list_of_runs_has_no_scores_or_reasons(client, session, operator, proposed):
    (run,) = client.get(f"/requests/{proposed.request_id}/matches").json()
    assert run["id"] == str(proposed.id)
    assert set(run) == {"id", "status", "sent_at", "outcome", "created_at"}

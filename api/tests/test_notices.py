# ruff: noqa: F401, F811 - the fixtures imported below are also arguments
"""Emails that something happened (#100): late when the server is down, never twice, no data."""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app import notices, worker
from app.families.service import create_family_request
from app.mail import MailError
from app.matching.service import fail_match
from app.models import (
    Caregiver,
    CareRecipient,
    CareRequest,
    Job,
    Match,
    Qualification,
    User,
)
from app.models.enums import (
    CaregiverStatus,
    JobStatus,
    MatchStatus,
    QualificationType,
    RequestStatus,
    Role,
)
from app.notices import Notice, tell_caregiver, tell_staff
from app.retention import erase_caregiver, erase_request
from app.schemas.requests import CareRequestIn
from tests.test_family_request import payload as family_payload
from tests.test_match_decision import client, operator, proposed, seeded, session
from tests.test_matching_pipeline import FakeLlm

pytestmark = pytest.mark.db

MARK = "zzsegreto"


@pytest.fixture(autouse=True)
def only_these_jobs(session: Session) -> None:
    session.execute(delete(Job))
    # Only the operator of each test wants emails.
    session.execute(update(User).values(email_notices=False))
    session.commit()


@pytest.fixture
def outbox(monkeypatch) -> list[tuple[str, str, str]]:
    sent: list[tuple[str, str, str]] = []
    monkeypatch.setattr(notices, "send_email", lambda to, s, b: sent.append((to, s, b)))
    return sent


@pytest.fixture
def anna(session: Session) -> Caregiver:
    """A candidate who can be approved, with private notes everywhere."""
    town = session.scalars(select(CareRecipient.municipality_code)).first()
    caregiver = Caregiver(
        first_name="Anna",
        last_name=MARK,
        birth_date=date(1980, 1, 1),
        gender="female",
        email=f"anna-{uuid.uuid4().hex[:8]}@example.org",
        phone="+390001234",
        municipality_code=town,
        bio=MARK,
        status=CaregiverStatus.CANDIDATE,
        qualifications=[
            Qualification(
                type=QualificationType.OSS,
                issuer=MARK,
                issued_on=date(2020, 1, 1),
                verified_at=datetime.now(UTC),
            )
        ],
    )
    session.add(caregiver)
    session.commit()
    return caregiver


def _work(session: Session) -> int:
    """Run every job that is due. Returns how many."""
    done = 0
    while worker.run_once("w", FakeLlm()):
        done += 1
    session.expire_all()
    return done


def _make_due(session: Session) -> None:
    session.execute(update(Job).values(run_after=datetime.now(UTC)))
    session.commit()


def _review(client: TestClient, caregiver: Caregiver, decision: str, **more: Any) -> None:
    body = {"decision": decision, "note": MARK} | more
    r = client.post(f"/caregivers/{caregiver.id}/review", json=body)
    assert r.status_code == 200, r.text


def test_a_caregiver_hears_every_decision(client, session, operator, outbox, anna) -> None:
    subjects = []
    for decision, more in (
        ("active", {"ccnl_level": "CS"}),
        ("suspended", {}),
        ("active", {"ccnl_level": "CS"}),
    ):
        _review(client, anna, decision, **more)
        assert outbox == []  # the page did not wait for the mail server
        assert _work(session) == 1
        [(to, subject, body)] = outbox
        assert to == anna.email and body.startswith("Ciao Anna,")
        assert "https://testserver/badante" in body
        assert MARK not in subject + body
        subjects.append(subject)
        outbox.clear()
    assert subjects == [
        "prontoBadante: il tuo profilo è attivo",
        "prontoBadante: il tuo profilo è in pausa",
        "prontoBadante: il tuo profilo è di nuovo attivo",
    ]


def test_a_refusal_is_neutral(client, session, operator, outbox, anna) -> None:
    _review(client, anna, "rejected")
    _work(session)
    [(_, subject, body)] = outbox
    assert subject == "prontoBadante: la tua candidatura"  # nothing on a lock screen
    assert "parla con un operatore" in body and MARK not in body


def test_a_late_notice_that_is_no_longer_true_is_not_sent(
    client, session, operator, outbox, anna
) -> None:
    _review(client, anna, "active", ccnl_level="CS")
    _review(client, anna, "suspended")
    assert _work(session) == 2
    assert [subject for _, subject, _ in outbox] == ["prontoBadante: il tuo profilo è in pausa"]


def _new_request(session: Session) -> CareRequest:
    form = family_payload()
    form["free_text"] = MARK
    form["requester"]["last_name"] = MARK
    form["care_recipient"]["first_name"] = MARK
    return create_family_request(session, CareRequestIn.model_validate(form), client_ip=None)


def test_no_staff_email_has_anything_about_the_family(session, operator, outbox) -> None:
    request = _new_request(session)
    match = Match(
        request_id=request.id,
        status=MatchStatus.RUNNING,
        model="t",
        prompt_version="t",
        weights_version=1,
    )
    session.add(match)
    request.status = RequestStatus.MATCHING
    session.commit()
    fail_match(session, match.id, f"error quoting {MARK}")
    tell_staff(session, request.id, Notice.CAREGIVER_ANSWERED)
    session.commit()
    assert _work(session) == 3
    assert len({subject for _, subject, _ in outbox}) == 3
    recipient = request.care_recipient
    words = {MARK, request.requester.first_name, request.requester.email, request.requester.phone}
    words |= {str(need) for need in recipient.functional_needs}
    for to, subject, body in outbox:
        assert to == operator.email
        # Take away the greeting and the link: what is left is the same for everybody.
        link = f"https://testserver/operatore/richieste/{request.id}"
        assert body.count(link) == 1
        text = subject + body.replace(link, "").replace("Ciao Operatrice,", "")
        assert not [word for word in words if word in text]


@pytest.mark.parametrize("notice", Notice)
def test_no_text_names_a_need_or_a_condition(notice: Notice) -> None:
    subject, body = notices.render(notice, "Anna", uuid.uuid4())
    text = (subject + body).lower()
    for word in ("salute", "malatt", "demenza", "igiene", "mobilità", "farmac", "anzian", "notte"):
        assert word not in text


def test_only_staff_who_want_them_get_emails(client, session, operator, outbox) -> None:
    assert client.get("/auth/email-notices").json() == {"enabled": True}
    r = client.put("/auth/email-notices", json={"enabled": False})
    assert (r.status_code, r.json()) == (200, {"enabled": False})
    session.expire_all()
    assert operator.email_notices is False
    request = _new_request(session)
    assert session.scalars(select(Job)).all() == []

    # Turned off while the email was waiting.
    client.put("/auth/email-notices", json={"enabled": True})
    tell_staff(session, request.id, Notice.NEW_REQUEST)
    session.commit()
    client.put("/auth/email-notices", json={"enabled": False})
    assert _work(session) == 1
    assert outbox == []


def test_the_answer_goes_to_who_follows_the_request(session, operator, outbox, proposed) -> None:
    colleague = User(
        email=f"col-{uuid.uuid4().hex[:8]}@example.org",
        full_name="Collega Prova",
        role=Role.OPERATOR,
        password_hash="x",
    )
    session.add(colleague)
    session.commit()
    tell_staff(session, proposed.request_id, Notice.CAREGIVER_ANSWERED, only=operator.id)
    session.commit()
    _work(session)
    assert [to for to, _, _ in outbox] == [operator.email]
    outbox.clear()
    # Whoever chose does not want emails any more: somebody has to know.
    operator.email_notices = False
    session.commit()
    tell_staff(session, proposed.request_id, Notice.CAREGIVER_ANSWERED, only=operator.id)
    session.commit()
    _work(session)
    assert [to for to, _, _ in outbox] == [colleague.email]
    session.execute(delete(User).where(User.id == colleague.id))
    session.commit()


def test_caregivers_do_not_choose_staff_emails(client, as_role) -> None:
    as_role(Role.CAREGIVER)
    assert client.get("/auth/email-notices").status_code == 403
    assert client.put("/auth/email-notices", json={"enabled": False}).status_code == 403


def test_a_mail_server_that_is_down_delays_and_does_not_block(
    client, session, operator, outbox, anna, monkeypatch
) -> None:
    def down(*_: str) -> None:
        raise MailError("email not sent: ConnectionRefusedError")

    with monkeypatch.context() as broken:
        broken.setattr(notices, "send_email", down)
        _review(client, anna, "active", ccnl_level="CS")
        # More times than any other job is allowed to fail.
        for attempt in range(1, worker.MAX_ATTEMPTS + 3):
            assert _work(session) == 1
            job = session.scalars(select(Job)).one()
            assert (job.status, job.attempts, job.progress) == (JobStatus.QUEUED, attempt, 0)
            assert job.run_after <= datetime.now(UTC) + timedelta(hours=1)
            _make_due(session)
    assert _work(session) == 1
    assert [to for to, _, _ in outbox] == [anna.email]
    assert _work(session) == 0


def test_a_mail_server_that_never_comes_back_is_given_up(
    session, outbox, anna, monkeypatch
) -> None:
    monkeypatch.setattr(notices, "MAX_ATTEMPTS", 2)

    def down(*_: str) -> None:
        raise MailError("email not sent: TimeoutError")

    monkeypatch.setattr(notices, "send_email", down)
    tell_caregiver(session, anna.id, Notice.APPLICATION_RECEIVED)
    session.commit()
    _work(session)
    _make_due(session)
    _work(session)
    job = session.scalars(select(Job)).one()
    assert (job.status, job.last_error) == (
        JobStatus.FAILED,
        "MailError: email not sent: TimeoutError",
    )


@pytest.mark.parametrize("stopped_politely", [True, False])
def test_a_worker_that_dies_while_sending_never_sends_twice(
    session, outbox, anna, monkeypatch, stopped_politely
) -> None:
    class Killed(BaseException):
        """Not an Exception: nothing in the worker catches it, like a kill."""

    def leaves_then_dies(to: str, subject: str, body: str) -> None:
        outbox.append((to, subject, body))
        raise Killed

    monkeypatch.setattr(notices, "send_email", leaves_then_dies)
    tell_caregiver(session, anna.id, Notice.APPLICATION_RECEIVED)
    session.commit()
    with pytest.raises(Killed):
        worker.run_once("w", FakeLlm())
    if stopped_politely:
        assert worker.release_jobs("w") == 0
    stale = datetime.now(UTC) - worker.LOCK_TIMEOUT - timedelta(minutes=1)
    session.execute(update(Job).values(locked_at=stale))
    session.commit()
    assert _work(session) == 0
    assert len(outbox) == 1
    assert session.scalars(select(Job.status)).one() is JobStatus.FAILED


def test_a_worker_that_dies_before_sending_tries_again(session, outbox, anna) -> None:
    tell_caregiver(session, anna.id, Notice.APPLICATION_RECEIVED)
    session.commit()
    assert worker.claim(session, "w") is not None
    assert worker.release_jobs("w") == 1
    session.commit()
    assert _work(session) == 1
    assert len(outbox) == 1


def test_an_action_that_fails_sends_nothing(client, session, operator, outbox, anna) -> None:
    r = client.post(f"/caregivers/{anna.id}/review", json={"decision": "active"})
    assert r.status_code == 422
    assert _work(session) == 0


def test_erased_people_leave_no_notices(session, operator, anna) -> None:
    request = _new_request(session)
    tell_caregiver(session, anna.id, Notice.APPLICATION_RECEIVED)
    session.commit()
    assert len(session.scalars(select(Job)).all()) == 2
    erase_caregiver(session, anna.id)
    erase_request(session, request.id)
    session.commit()
    assert session.scalars(select(Job)).all() == []

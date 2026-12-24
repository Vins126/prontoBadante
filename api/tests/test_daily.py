# ruff: noqa: F401, F811 - the fixtures imported below are also arguments
"""The run of every night and "Da fare oggi" (#101)."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app import daily, todo, worker
from app.db import get_engine
from app.families.callbacks import RETENTION
from app.main import app
from app.models import (
    AuditLog,
    CallbackRequest,
    Caregiver,
    CareRequest,
    Job,
    Match,
    MatchCandidate,
    Qualification,
    User,
)
from app.models.enums import (
    CaregiverStatus,
    JobStatus,
    MatchOutcome,
    MatchStatus,
    QualificationType,
    RequestStatus,
    Role,
)
from app.security import current_user
from tests.test_matching_pipeline import FakeLlm, seeded, session

pytestmark = pytest.mark.db


@pytest.fixture(autouse=True)
def no_jobs(session: Session) -> None:
    session.execute(delete(Job))
    session.commit()


@pytest.mark.parametrize(
    ("now", "day"),
    [
        # Winter, UTC+1: the run is at 02:00 UTC.
        ("2027-01-15T01:59:59+00:00", "2027-01-14"),
        ("2027-01-15T02:00:00+00:00", "2027-01-15"),
        ("2027-01-15T23:30:00+00:00", "2027-01-15"),
        # Summer, UTC+2.
        ("2027-07-15T00:59:59+00:00", "2027-07-14"),
        ("2027-07-15T01:00:00+00:00", "2027-07-15"),
        # 28 March 2027: from 01:59 to 03:00.
        ("2027-03-28T00:59:59+00:00", "2027-03-27"),
        ("2027-03-28T01:00:00+00:00", "2027-03-28"),
        # 31 October 2027: 02:30 comes twice, 03:00 once.
        ("2027-10-31T00:30:00+00:00", "2027-10-30"),
        ("2027-10-31T01:30:00+00:00", "2027-10-30"),
        ("2027-10-31T02:00:00+00:00", "2027-10-31"),
    ],
)
def test_the_day_changes_at_three_in_rome(now: str, day: str) -> None:
    assert daily.day_to_run(datetime.fromisoformat(now)) == date.fromisoformat(day)


def test_many_workers_one_run_and_a_missed_day_is_caught_up(session) -> None:
    now = datetime(2027, 1, 15, 12, tzinfo=UTC)

    def ask(_: int) -> bool:
        with Session(get_engine()) as own:
            return daily.ensure_scheduled(own, now)

    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(ask, range(16))) == 1
    # Off for three days: one run, for the last day.
    assert daily.ensure_scheduled(session, now + timedelta(days=3)) is True
    assert daily.ensure_scheduled(session, now + timedelta(days=3)) is False
    days = session.scalars(select(Job.payload["day"].astext).order_by(Job.created_at)).all()
    assert days == ["2027-01-15", "2027-01-18"]


def test_the_worker_schedules_runs_and_finishes_it(session) -> None:
    session.execute(delete(CallbackRequest))
    old = datetime.now(UTC) - RETENTION
    session.add(CallbackRequest(first_name="Rosa", phone="+390001", created_at=old))
    session.add(CallbackRequest(first_name="Piero", phone="+390002"))
    session.commit()
    worker.schedule_daily()
    worker.schedule_daily()
    assert worker.run_once("w", FakeLlm()) is True
    assert worker.run_once("w", FakeLlm()) is False
    job = session.scalars(select(Job)).one()
    assert (job.kind, job.status, job.last_error) == ("daily", JobStatus.DONE, None)
    assert session.scalars(select(CallbackRequest.first_name)).all() == ["Piero"]
    session.execute(delete(CallbackRequest))
    session.commit()


def test_a_failed_run_is_retried_then_given_up_without_touching_matches(
    session, monkeypatch
) -> None:
    def broken(_: Session) -> None:
        raise RuntimeError("disk full")

    monkeypatch.setattr(daily, "run", broken)
    before = session.scalar(select(func.count()).select_from(Match))
    worker.schedule_daily()
    for _ in range(worker.MAX_ATTEMPTS):
        session.execute(update(Job).values(run_after=datetime.now(UTC)))
        session.commit()
        assert worker.run_once("w", FakeLlm()) is True
    session.expire_all()
    job = session.scalars(select(Job)).one()
    assert (job.status, job.attempts) == (JobStatus.FAILED, worker.MAX_ATTEMPTS)
    assert "disk full" in (job.last_error or "")
    assert session.scalar(select(func.count()).select_from(Match)) == before


def test_a_run_whose_worker_always_dies_is_given_up(session) -> None:
    worker.schedule_daily()
    stale = datetime.now(UTC) - timedelta(hours=1)
    session.execute(
        update(Job).values(status=JobStatus.RUNNING, attempts=worker.MAX_ATTEMPTS, locked_at=stale)
    )
    session.commit()
    assert worker.claim(session, "w") is None
    assert session.scalars(select(Job.status)).one() is JobStatus.FAILED


def test_a_database_error_does_not_stop_the_worker(monkeypatch) -> None:
    def down(_: Session) -> bool:
        raise OperationalError("select", {}, Exception("down"))

    monkeypatch.setattr(daily, "ensure_scheduled", down)
    worker.schedule_daily()


# "Da fare oggi": noon in Rome on 15 March 2027.
NOW = datetime(2027, 3, 15, 11, tzinfo=UTC)
TODAY = date(2027, 3, 15)


@pytest.fixture
def staff(session: Session):
    user = session.scalars(select(User).where(User.role == Role.OPERATOR)).first()
    app.dependency_overrides[current_user] = lambda: user
    yield user
    app.dependency_overrides.pop(current_user, None)


@pytest.fixture
def proposal(session: Session):
    """A proposal sent to a family, in a request of its own. Removed at the end."""
    request = session.scalars(select(CareRequest).order_by(CareRequest.id)).first()
    caregiver = session.scalars(select(Caregiver).order_by(Caregiver.id)).first()
    was = request.status
    request.status = RequestStatus.OUTCOME_SENT
    match = Match(
        request_id=request.id,
        status=MatchStatus.COMPLETED,
        model="fake",
        prompt_version="x",
        weights_version=1,
        sent_at=NOW - timedelta(days=1),
    )
    session.add(match)
    session.flush()
    chosen = MatchCandidate(
        match_id=match.id, caregiver_id=caregiver.id, rank=1, score_percent=80, criterion_scores={}
    )
    session.add(chosen)
    session.flush()
    match.selected_candidate_id = chosen.id
    session.commit()
    yield match
    session.rollback()
    match.selected_candidate_id = None
    session.flush()
    session.delete(match)
    request.status = was
    session.commit()


class _Request:
    client = None
    headers: dict[str, str] = {}


def _todo(session: Session, staff: User):  # type: ignore[no-untyped-def]
    session.commit()
    return todo.list_todo(session, staff, _Request(), NOW)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("sent", "listed"),
    [
        ("2027-03-12T22:59:59+00:00", True),  # 23:59:59 in Rome, three days ago
        ("2027-03-12T23:00:00+00:00", False),  # midnight: two days ago
    ],
)
def test_family_silent_for_three_days(session, staff, proposal, sent: str, listed: bool) -> None:
    proposal.sent_at = datetime.fromisoformat(sent)
    found = _todo(session, staff).unanswered_proposals
    assert [item.request_id for item in found] == ([proposal.request_id] if listed else [])


def test_a_call_without_answer_starts_the_three_days_again(session, staff, proposal) -> None:
    proposal.sent_at = NOW - timedelta(days=10)
    proposal.outcome = MatchOutcome.NO_ANSWER
    proposal.outcome_at = NOW - timedelta(days=2)
    assert _todo(session, staff).unanswered_proposals == []
    proposal.outcome_at = NOW - timedelta(days=3)
    [item] = _todo(session, staff).unanswered_proposals
    assert item.last_contact_on == TODAY - timedelta(days=3)


def test_a_yes_from_the_page_is_not_a_missing_answer(session, staff, proposal) -> None:
    proposal.sent_at = NOW - timedelta(days=10)
    proposal.family_accepted_at = NOW
    assert _todo(session, staff).unanswered_proposals == []


@pytest.mark.parametrize(
    ("accepted", "listed"),
    [("2027-02-13T22:59:59+00:00", True), ("2027-02-13T23:00:00+00:00", False)],
)
def test_thirty_day_check(session, staff, proposal, accepted: str, listed: bool) -> None:
    session.get(CareRequest, proposal.request_id).status = RequestStatus.PLACED
    proposal.outcome = MatchOutcome.ACCEPTED
    proposal.outcome_at = datetime.fromisoformat(accepted)
    found = _todo(session, staff)
    assert [i.request_id for i in found.follow_ups] == ([proposal.request_id] if listed else [])
    assert found.unanswered_proposals == []


def test_qualifications_about_to_expire(session, staff) -> None:
    caregiver = session.scalars(
        select(Caregiver).where(Caregiver.status == CaregiverStatus.ACTIVE).order_by(Caregiver.id)
    ).first()
    session.execute(update(Qualification).values(verified_at=None, verified_by=None))

    def add(kind: QualificationType, expires: date | None, verified: bool = True) -> None:
        session.add(
            Qualification(
                caregiver_id=caregiver.id,
                type=kind,
                issuer="Regione",
                issued_on=date(2020, 1, 1),
                expires_on=expires,
                verified_at=NOW if verified else None,
            )
        )

    def listed() -> list[date]:
        session.flush()
        return [q.expires_on for q in todo._expiring(session, TODAY)]

    add(QualificationType.OSS, TODAY + timedelta(days=60))
    add(QualificationType.UNI_11766, TODAY + timedelta(days=61))
    add(QualificationType.FIRST_AID, TODAY - timedelta(days=1))
    add(QualificationType.REGIONAL_FAMILY_ASSISTANT, TODAY, verified=False)
    assert listed() == [TODAY - timedelta(days=1), TODAY + timedelta(days=60)]
    add(QualificationType.OSS, TODAY + timedelta(days=700))  # renewed
    assert listed() == [TODAY - timedelta(days=1)]
    caregiver.status = CaregiverStatus.SUSPENDED
    assert listed() == []
    session.rollback()


def test_endpoint_is_for_staff_and_audited_with_ids_only(client, session, staff, proposal) -> None:
    proposal.sent_at = datetime.now(UTC) - timedelta(days=10)
    session.commit()
    response = client.get("/todo")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    [item] = response.json()["unanswered_proposals"]
    row = session.scalars(
        select(AuditLog).where(AuditLog.action == "todo.listed").order_by(AuditLog.id.desc())
    ).first()
    assert row.actor_user_id == staff.id and str(proposal.request_id) in str(row.details)
    assert item["requester_name"] not in str(row.details)
    app.dependency_overrides.pop(current_user)
    assert client.get("/todo").status_code == 401

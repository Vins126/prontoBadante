# ruff: noqa: F401, F811 - the fixtures imported below are also arguments
"""Erasure of old requests and rejected applications (#67)."""

import uuid
from datetime import UTC, date, datetime, time

import pytest
from sqlalchemy import MetaData, String, Table, cast, delete, func, inspect, or_, select
from sqlalchemy.orm import Session

from app import daily, retention
from app.models import (
    AuditLog,
    Caregiver,
    CareRecipient,
    CareRequest,
    Job,
    LlmCall,
    Match,
    MatchCandidate,
    PastOutcome,
    Qualification,
    Requester,
    User,
)
from app.models.enums import (
    AvailabilityType,
    CaregiverStatus,
    Gender,
    LlmPurpose,
    MatchOutcome,
    MatchStatus,
    QualificationType,
    Relationship,
    RequestStatus,
    Role,
)
from tests.test_matching_pipeline import seeded, session

pytestmark = pytest.mark.db

CLOSED = datetime(2026, 3, 10, 9, tzinfo=UTC)
TODAY = date(2027, 3, 10)


@pytest.fixture(autouse=True)
def leave_nothing(session: Session):
    yield
    session.rollback()
    session.execute(delete(PastOutcome))
    session.commit()


def _family(session: Session, mark: str, status=RequestStatus.CLOSED) -> CareRequest:  # type: ignore[no-untyped-def]
    """A request where every text about the family contains `mark`."""
    town = session.scalar(select(CareRecipient.municipality_code).limit(1))
    requester = Requester(
        first_name=mark,
        last_name=mark,
        email=f"{mark}@example.org",
        phone=mark,
        relationship_to_recipient=Relationship.CHILD,
    )
    session.add(requester)
    session.flush()
    recipient = CareRecipient(
        requester_id=requester.id,
        first_name=mark,
        birth_year=1940,
        municipality_code=town,
        street=mark,
        house_number="1",
        functional_needs=[],
        languages=["it"],
        cooking_habits=mark,
        religious_practices_to_respect=mark,
    )
    session.add(recipient)
    session.flush()
    request = CareRequest(
        requester_id=requester.id,
        care_recipient_id=recipient.id,
        status=status,
        care_type=AvailabilityType.DAY,
        weekdays=[1],
        start_time=time(9),
        end_time=time(12),
        start_date=date(2026, 1, 1),
        free_text=mark,
        extracted={"summary": mark},
        consent_declared_at=CLOSED,
    )
    session.add(request)
    session.flush()
    if status in (RequestStatus.CLOSED, RequestStatus.CANCELLED):
        request.closed_at = CLOSED
    return request


def _match(session: Session, request: CareRequest, mark: str) -> Match:
    caregiver_id = session.scalar(
        select(Caregiver.id)
        .where(Caregiver.status == CaregiverStatus.ACTIVE)
        .order_by(Caregiver.created_at, Caregiver.id)
        .limit(1)
    )
    match = Match(
        request_id=request.id,
        status=MatchStatus.COMPLETED,
        model="fake",
        prompt_version="p@1",
        weights_version=1,
        operator_note=mark,
        sent_note=mark,
        outcome=MatchOutcome.ACCEPTED,
        outcome_note=mark,
        follow_up_note=mark,
    )
    session.add(match)
    session.flush()
    chosen = MatchCandidate(
        match_id=match.id,
        caregiver_id=caregiver_id,
        rank=2,
        score_percent=80,
        criterion_scores={"skills_fit": {"score": 4, "reason": mark}},
        strengths=[mark],
        weaknesses=[mark],
    )
    session.add(chosen)
    session.flush()
    match.selected_candidate_id = chosen.id
    session.add(LlmCall(match_id=match.id, purpose=LlmPurpose.JUDGE, model="fake", **_CALL))
    session.add(Job(kind="run_match", payload={"match_id": str(match.id)}))
    session.flush()
    return match


_CALL = {"prompt_version": "p@1", "attempt": 1, "success": True, "latency_ms": 1}


def _application(session: Session, mark: str, status=CaregiverStatus.REJECTED) -> Caregiver:  # type: ignore[no-untyped-def]
    town = session.scalar(select(CareRecipient.municipality_code).limit(1))
    user = User(
        email=f"{mark}@example.org", password_hash=mark, role=Role.CAREGIVER, full_name=mark
    )
    session.add(user)
    session.flush()
    caregiver = Caregiver(
        user_id=user.id,
        first_name=mark,
        last_name=mark,
        birth_date=date(1980, 1, 1),
        gender=Gender.FEMALE,
        email=f"{mark}@example.org",
        phone=mark,
        municipality_code=town,
        street=mark,
        bio=mark,
        cooking_styles=[mark],
        review_note=mark,
        status=status,
        reviewed_at=CLOSED,
    )
    session.add(caregiver)
    session.flush()
    session.add(
        Qualification(
            caregiver_id=caregiver.id,
            type=QualificationType.OSS,
            title=mark,
            issuer=mark,
            issued_on=date(2020, 1, 1),
        )
    )
    return caregiver


def _audit(session: Session, entity_id: uuid.UUID, kind: str, mark: str, user=None) -> int:  # type: ignore[no-untyped-def]
    row = AuditLog(
        actor_kind=kind,
        actor_user_id=user,
        action="test.action",
        entity_type="test",
        entity_id=str(entity_id),
        ip="203.0.113.7",
        details={"note": mark},
    )
    session.add(row)
    session.flush()
    return row.id


def _tables_with(session: Session, mark: str) -> list[str]:
    """Every table of the database with `mark` anywhere in a row: new tables are covered too."""
    connection = session.connection()
    found = []
    for name in inspect(connection).get_table_names():
        table = Table(name, MetaData(), autoload_with=connection)
        anywhere = or_(*(cast(column, String).ilike(f"%{mark}%") for column in table.columns))
        if session.scalar(select(func.count()).select_from(table).where(anywhere)):
            found.append(name)
    return found


@pytest.mark.parametrize(
    ("closed", "today", "expired"),
    [
        ("2026-03-10T09:00:00+00:00", "2027-03-09", False),
        ("2026-03-10T09:00:00+00:00", "2027-03-10", True),
        # 23:30 UTC is already the day after in Rome.
        ("2026-03-10T23:30:00+00:00", "2027-03-10", False),
        ("2026-03-10T23:30:00+00:00", "2027-03-11", True),
        ("2024-02-29T09:00:00+00:00", "2025-02-28", True),
    ],
)
def test_requests_expire_after_twelve_months(session, closed, today, expired) -> None:
    for status in (RequestStatus.CLOSED, RequestStatus.CANCELLED):
        request = _family(session, "x", status)
        request.closed_at = datetime.fromisoformat(closed)
        session.flush()
        found = retention.find_expired(session, date.fromisoformat(today)).requests
        assert (request.id in found) is expired


@pytest.mark.parametrize(("today", "expired"), [("2026-09-09", False), ("2026-09-10", True)])
def test_rejected_applications_expire_after_six_months(session, today, expired) -> None:
    caregiver = _application(session, "x")
    found = retention.find_expired(session, date.fromisoformat(today)).applications
    assert (caregiver.id in found) is expired


def test_open_requests_and_other_caregivers_are_never_found(session) -> None:
    far = date(2090, 1, 1)
    over = {RequestStatus.CLOSED, RequestStatus.CANCELLED}
    kept = {_family(session, "x", s).id for s in RequestStatus if s not in over}
    people = {
        _application(session, f"x{i}", s).id
        for i, s in enumerate(CaregiverStatus)
        if s is not CaregiverStatus.REJECTED
    }
    found = retention.find_expired(session, far)
    assert not kept & set(found.requests)
    assert not people & set(found.applications)


def test_nothing_about_the_family_is_left_anywhere(session) -> None:
    mark = f"zz{uuid.uuid4().hex[:16]}"
    other_mark = f"zz{uuid.uuid4().hex[:16]}"
    request, other = _family(session, mark), _family(session, other_mark)
    match, _ = _match(session, request, mark), _match(session, other, other_mark)
    rows = [_audit(session, request.id, "family", mark), _audit(session, match.id, "user", mark)]
    before = _tables_with(session, mark)
    assert {"care_requests", "requesters", "match_candidates", "audit_logs"} <= set(before)
    others = _tables_with(session, other_mark)

    assert retention.erase_request(session, request.id) is True
    session.flush()
    assert _tables_with(session, mark) == []
    assert _tables_with(session, other_mark) == others
    assert _tables_with(session, str(match.id)) == ["audit_logs"]
    family_row, staff_row = (session.get(AuditLog, row) for row in rows)
    assert (family_row.ip, family_row.details) == (None, None)
    assert (str(staff_row.ip), staff_row.details) == ("203.0.113.7", None)
    assert session.scalar(select(func.count()).where(LlmCall.match_id.is_(None))) >= 1

    [past] = session.scalars(select(PastOutcome)).all()
    assert (past.year, past.care_type, past.outcome) == (2026, "day", "accepted")
    assert (past.rank, past.criterion_scores) == (2, {"skills_fit": 4})
    # A second run finds nothing to do.
    assert retention.erase_request(session, request.id) is False


def test_a_family_with_another_request_keeps_its_data(session) -> None:
    first = _family(session, "x")
    second = _family(session, "y", RequestStatus.SUBMITTED)
    second.requester_id, second.care_recipient_id = first.requester_id, first.care_recipient_id
    session.flush()
    requester_id = first.requester_id
    retention.erase_request(session, first.id)
    assert session.get(Requester, requester_id) is not None
    assert session.get(CareRequest, second.id) is not None


def test_nothing_about_a_rejected_caregiver_is_left(session) -> None:
    mark = f"zz{uuid.uuid4().hex[:16]}"
    caregiver = _application(session, mark)
    user_id = caregiver.user_id
    row = _audit(session, caregiver.id, "user", mark, user_id)
    login = _audit(session, uuid.uuid4(), "user", mark, user_id)
    assert retention.erase_caregiver(session, caregiver.id) is True
    session.flush()
    assert _tables_with(session, mark) == []
    assert _tables_with(session, str(user_id)) == []
    for audit_id in (row, login):
        kept = session.get(AuditLog, audit_id)
        assert (kept.actor_user_id, kept.ip, kept.details) == (None, None, None)
    assert retention.erase_caregiver(session, caregiver.id) is False


def test_a_caregiver_leaves_the_searches_of_families(session) -> None:
    mark = f"zz{uuid.uuid4().hex[:16]}"
    caregiver = _application(session, mark, CaregiverStatus.ACTIVE)
    request = _family(session, "x")
    chosen, other = _match(session, request, "x"), _match(session, request, "x")
    session.get(MatchCandidate, chosen.selected_candidate_id).caregiver_id = caregiver.id
    session.add(
        MatchCandidate(
            match_id=other.id,
            caregiver_id=caregiver.id,
            rank=1,
            score_percent=90,
            criterion_scores={},
            strengths=[mark],
            weaknesses=[],
        )
    )
    other.operator_note = f"Meglio di {mark.upper()}"
    session.flush()

    assert retention.erase_caregiver(session, caregiver.id) is True
    session.flush()
    assert _tables_with(session, mark) == []
    # The family keeps its searches and its answer; only the notes that name her go.
    assert (chosen.selected_candidate_id, chosen.outcome) == (None, MatchOutcome.ACCEPTED)
    assert (chosen.sent_note, chosen.outcome_note) == (None, None)
    assert (other.operator_note, other.outcome_note) == (None, "x")
    assert other.selected_candidate_id is not None
    # Each answer is counted once: hers now, the other when the request goes.
    assert session.scalar(select(func.count()).select_from(PastOutcome)) == 1
    retention.erase_request(session, request.id)
    session.flush()
    assert session.scalar(select(func.count()).select_from(PastOutcome)) == 2


def test_a_caregiver_in_use_is_refused(session) -> None:
    placed = _application(session, "zzplaced", CaregiverStatus.BUSY)
    with pytest.raises(retention.StillInUseError, match="placed"):
        retention.erase_caregiver(session, placed.id)

    request = _family(session, "x", RequestStatus.PROPOSED)
    match = _match(session, request, "x")
    match.outcome = None
    proposed = _application(session, "zzproposed", CaregiverStatus.ACTIVE)
    session.get(MatchCandidate, match.selected_candidate_id).caregiver_id = proposed.id
    session.flush()
    with pytest.raises(retention.StillInUseError, match="proposal"):
        retention.erase_caregiver(session, proposed.id)
    match.outcome = MatchOutcome.DECLINED
    session.flush()
    assert retention.erase_caregiver(session, proposed.id) is True


def test_the_nightly_job_erases_audits_and_goes_on_after_a_problem(
    session, monkeypatch, capsys
) -> None:
    ids = [_family(session, "x").id for _ in range(3)]
    applicant = _application(session, f"zz{uuid.uuid4().hex[:16]}").id
    session.commit()

    monkeypatch.setattr("sys.argv", ["retention"])
    retention.main()
    assert "to erase:" in capsys.readouterr().out
    assert session.get(CareRequest, ids[0]) is not None
    session.commit()

    erase, broken = retention.erase_request, ids[1]

    def fragile(own: Session, request_id: uuid.UUID) -> bool:
        if request_id == broken:
            raise ValueError("cannot")
        return erase(own, request_id)

    monkeypatch.setattr(retention, "erase_request", fragile)
    with pytest.raises(RuntimeError, match="1 expired records"):
        retention.erase_expired(session, TODAY)
    session.expire_all()
    assert [session.get(CareRequest, i) is None for i in ids] == [True, False, True]
    assert session.get(Caregiver, applicant) is None

    monkeypatch.setattr(retention, "erase_request", erase)
    monkeypatch.setattr(daily, "erase_expired", lambda own: retention.erase_expired(own, TODAY))
    daily.run(session)
    rows = session.scalars(
        select(AuditLog).where(AuditLog.action.like("retention.%"), AuditLog.at.is_not(None))
    ).all()
    erased = [row.entity_id for row in rows]
    assert sorted(erased) == sorted(str(i) for i in [*ids, applicant])  # one row for each
    assert {(row.actor_kind, row.details, row.ip) for row in rows} == {("system", None, None)}


def test_closing_time_follows_the_status(session) -> None:
    request = _family(session, "x", RequestStatus.SUBMITTED)
    assert request.closed_at is None
    request.status = RequestStatus.CANCELLED
    first = request.closed_at
    assert first is not None
    request.status = RequestStatus.CLOSED
    assert request.closed_at == first
    request.status = RequestStatus.IN_REVIEW
    assert request.closed_at is None

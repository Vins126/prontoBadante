"""Part-time commitments (#99): a few hours a week do not take the whole week away."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.caregivers.service import replace_availabilities
from app.matching.alternatives import find_alternatives
from app.matching.commitments import (
    HOURS_TAKEN,
    TRAVEL_MINUTES,
    Commitment,
    commitments_of,
    has_time_left,
    is_busy,
    overlaps,
)
from app.matching.criteria import HardFilter
from app.models import AuditLog, Availability, Caregiver, CareRequest, Match, MatchCandidate, User
from app.models.enums import (
    AvailabilityType,
    CaregiverStatus,
    ContactChannel,
    MatchStatus,
    RequestStatus,
    Role,
)
from app.retention import StillInUseError, erase_caregiver
from app.schemas.caregivers import AvailabilityIn
from app.schemas.common import Period, Schedule

# Fixtures of the decision tests: seeded database, session, operator, client, outbox.
from tests.test_match_decision import (  # noqa: F401
    client,
    operator,
    outbox,
    seeded,
    session,
)
from tests.test_matching_filters import slot

MONDAY = date(2027, 1, 11)
EVERY_DAY = frozenset(range(1, 8))


def work(**kw: Any) -> Commitment:
    base: dict[str, Any] = {
        "care_type": AvailabilityType.HOURLY,
        "weekdays": frozenset({1}),
        "start_date": MONDAY,
        "start_time": time(9),
        "end_time": time(12),
    }
    return Commitment(**(base | kw))


@pytest.mark.parametrize(
    ("other", "meets"),
    [
        ({"start_time": time(11), "end_time": time(14)}, True),
        ({"start_time": time(12), "end_time": time(14)}, True),  # no time to get there
        ({"start_time": time(12, 30), "end_time": time(14)}, False),
        ({"weekdays": frozenset({2})}, False),
        ({"start_date": MONDAY + timedelta(weeks=20)}, True),  # a placement still to start
        ({"start_date": date(2026, 12, 1), "end_date": date(2027, 1, 3)}, False),
        ({"start_date": date(2026, 12, 1), "end_date": date(2027, 1, 4)}, True),
        # Sunday night ends on Monday at 9:00, Monday night starts after the work is over.
        ({"weekdays": frozenset({7}), "start_time": time(21), "end_time": time(9)}, True),
        ({"weekdays": frozenset({7}), "start_time": time(21), "end_time": time(8)}, False),
        ({"weekdays": frozenset({1}), "start_time": time(21), "end_time": time(8)}, False),
        # Who lives in is there all day, on the days she lives there.
        ({"care_type": AvailabilityType.LIVE_IN, "weekdays": EVERY_DAY}, True),
        ({"care_type": AvailabilityType.LIVE_IN, "weekdays": frozenset({3, 4})}, False),
    ],
)
def test_jobs_that_meet(other: dict[str, Any], meets: bool) -> None:
    first = work(start_date=date(2027, 1, 4))
    second = work(**other)
    assert overlaps(first, second) is meets
    assert overlaps(second, first) is meets


def _real_hours(job: Commitment, until: date) -> list[tuple[datetime, datetime]]:
    """Every shift of the job on the calendar: the slow and obvious way."""
    shifts = []
    day = job.start_date
    while day <= min(job.end_date or until, until):
        if day.isoweekday() in job.weekdays:
            if job.care_type is AvailabilityType.LIVE_IN or not (job.start_time and job.end_time):
                start, end = time(), time()
            else:
                start, end = job.start_time, job.end_time
            begins, ends = datetime.combine(day, start), datetime.combine(day, end)
            shifts.append((begins, ends if ends > begins else ends + timedelta(days=1)))
        day += timedelta(days=1)
    return shifts


quarter_hours = st.integers(0, 95).map(lambda q: time(q // 4, q % 4 * 15))


@st.composite
def jobs(draw: st.DrawFn) -> Commitment:
    start = MONDAY + timedelta(days=draw(st.integers(0, 20)))
    length = draw(st.none() | st.integers(0, 20))
    care_type = draw(st.sampled_from(AvailabilityType))
    no_hours = care_type is AvailabilityType.LIVE_IN
    return Commitment(
        care_type=care_type,
        weekdays=draw(st.frozensets(st.integers(1, 7), min_size=1)),
        start_date=start,
        end_date=None if length is None else start + timedelta(days=length),
        start_time=None if no_hours else draw(quarter_hours),
        end_time=None if no_hours else draw(quarter_hours),
    )


@given(jobs(), jobs())
def test_overlap_is_the_same_as_on_the_calendar(a: Commitment, b: Commitment) -> None:
    until = MONDAY + timedelta(weeks=9)  # every pair of weekdays has met by then
    margin = timedelta(minutes=TRAVEL_MINUTES)
    meet = any(
        s1 < e2 + margin and s2 < e1 + margin
        for s1, e1 in _real_hours(a, until)
        for s2, e2 in _real_hours(b, until)
    )
    assert overlaps(a, b) is meet
    assert overlaps(b, a) is meet


@given(jobs())
@example(work())
def test_nobody_does_the_same_job_twice(job: Commitment) -> None:
    happens = bool(_real_hours(job, MONDAY + timedelta(weeks=9)))
    assert overlaps(job, job) is happens


@pytest.mark.parametrize(
    ("commitment", "left"),
    [
        ({"weekdays": EVERY_DAY, "start_time": time(7), "end_time": time(15)}, False),
        ({"weekdays": EVERY_DAY, "start_time": time(7), "end_time": time(14)}, False),  # 30 min
        ({"weekdays": EVERY_DAY, "start_time": time(7), "end_time": time(13)}, True),
        ({"weekdays": EVERY_DAY - {7}, "start_time": time(7), "end_time": time(15)}, True),
        # The night before eats the morning.
        ({"weekdays": EVERY_DAY, "start_time": time(20), "end_time": time(14)}, False),
        # Free again when it ends.
        (
            {
                "weekdays": EVERY_DAY,
                "start_time": time(7),
                "end_time": time(15),
                "end_date": date(2027, 3, 1),
            },
            True,
        ),
    ],
)
def test_time_left_in_the_week(commitment: dict[str, Any], left: bool) -> None:
    windows = [slot()]  # every day, 7:00-15:00
    assert has_time_left(windows, [work(**commitment)]) is left
    assert is_busy(windows, [work(**commitment)]) is not left


def test_live_in_is_always_busy_and_no_commitment_never_is() -> None:
    windows = [slot(), slot(type=AvailabilityType.LIVE_IN, start_time=None, end_time=None)]
    live_in = work(care_type=AvailabilityType.LIVE_IN, weekdays=frozenset({1, 2}))
    assert is_busy(windows, [live_in])
    assert not is_busy(windows, [work()])
    assert not is_busy([], [])


# --- on the database -------------------------------------------------------------------


@pytest.fixture
def anna(session: Session) -> Caregiver:  # noqa: F811
    """Active, nobody's choice, free every day from 8 to 18."""
    session.execute(update(Match).values(selected_candidate_id=None))
    taken = select(MatchCandidate.caregiver_id)
    caregiver = session.scalars(
        select(Caregiver).where(
            Caregiver.status == CaregiverStatus.ACTIVE, Caregiver.id.not_in(taken)
        )
    ).first()
    assert caregiver is not None
    caregiver.availabilities = [
        Availability(
            type=AvailabilityType.DAY,
            weekdays=list(range(1, 8)),
            start_time=time(8),
            end_time=time(18),
            available_from=date(2026, 1, 1),
        )
    ]
    session.commit()
    return caregiver


def _sent(session: Session, caregiver: Caregiver, **hours: Any) -> Match:  # noqa: F811
    """A request whose family has the proposal of this caregiver."""
    request = session.scalars(
        select(CareRequest)
        .where(
            CareRequest.status.in_([RequestStatus.SUBMITTED, RequestStatus.IN_REVIEW]),
            CareRequest.replaces_request_id.is_(None),  # not the one a test has just made
        )
        .order_by(CareRequest.id)
    ).first()
    assert request is not None
    base = {
        "care_type": AvailabilityType.HOURLY,
        "weekdays": [1, 3],
        "start_time": time(9),
        "end_time": time(12),
        "start_date": MONDAY,
        "end_date": None,
    }
    for name, value in (base | hours).items():
        setattr(request, name, value)
    request.status = RequestStatus.OUTCOME_SENT
    now = datetime.now(UTC)
    match = Match(
        request_id=request.id,
        status=MatchStatus.COMPLETED,
        model="test",
        prompt_version="test",
        weights_version=1,
        decided_at=now,
        caregiver_confirmed_at=now,
        sent_at=now,
        sent_channel=ContactChannel.PHONE,
    )
    match.candidates = [
        MatchCandidate(caregiver_id=caregiver.id, rank=1, score_percent=80, criterion_scores={})
    ]
    session.add(match)
    session.flush()
    match.selected_candidate_id = match.candidates[0].id
    session.commit()
    return match


def _accept(client: Any, match_id: uuid.UUID) -> Any:  # noqa: F811
    return client.post(f"/matches/{match_id}/outcome", json={"outcome": "accepted"})


def _status(session: Session, caregiver: Caregiver) -> CaregiverStatus:  # noqa: F811
    session.expire_all()
    return caregiver.status


@pytest.mark.db
def test_a_part_time_placement_leaves_the_other_hours(
    client,  # noqa: F811
    session,  # noqa: F811
    operator,  # noqa: F811
    anna,
) -> None:
    first = _sent(session, anna)
    assert _accept(client, first.id).status_code == 200
    assert _status(session, anna) is CaregiverStatus.ACTIVE

    shown = client.get(f"/caregivers/{anna.id}").json()["commitments"]
    assert [c["schedule"]["weekdays"] for c in shown] == [[1, 3]]
    assert set(shown[0]) == {"care_type", "schedule", "period"}  # nothing about the family

    # The same hours for another family: refused, and nothing changes.
    clash = _sent(session, anna, weekdays=[3], start_time=time(11), end_time=time(16))
    answer = _accept(client, clash.id)
    assert (answer.status_code, answer.json()["detail"]) == (409, HOURS_TAKEN)
    session.expire_all()
    assert session.get_one(CareRequest, clash.request_id).status is RequestStatus.OUTCOME_SENT

    # The afternoon is free. Together they leave other days, so she can still be proposed.
    other = _sent(session, anna, weekdays=[3], start_time=time(14), end_time=time(17))
    assert _accept(client, other.id).status_code == 200
    assert _status(session, anna) is CaregiverStatus.ACTIVE

    with pytest.raises(StillInUseError):
        erase_caregiver(session, anna.id)
    session.rollback()

    # The end of the first job frees its hours, and only those.
    ended = client.post(f"/matches/{first.id}/follow-up", json={"status": "ended"})
    assert ended.status_code == 200, ended.text
    session.expire_all()
    left = commitments_of(session, [anna.id])[anna.id]
    assert [c.start_time for c in left] == [time(14)]


@pytest.mark.db
def test_busy_when_nothing_is_left_and_active_again_with_new_hours(
    client,  # noqa: F811
    session,  # noqa: F811
    operator,  # noqa: F811
    anna,
) -> None:
    match = _sent(session, anna, weekdays=list(range(1, 8)), start_time=time(8), end_time=time(18))
    assert _accept(client, match.id).status_code == 200
    assert _status(session, anna) is CaregiverStatus.BUSY

    user = User(
        email=f"anna-{uuid.uuid4().hex[:8]}@example.org",
        full_name="Anna Prova",
        role=Role.CAREGIVER,
        password_hash="x",
    )
    session.add(user)
    session.flush()
    anna.user_id = user.id
    session.commit()
    nights = AvailabilityIn(
        type=AvailabilityType.NIGHT,
        schedule=Schedule(weekdays=[5], start_time=time(21), end_time=time(7)),
        period=Period(start=date(2026, 1, 1)),
    )
    replace_availabilities(session, user, [nights])
    assert _status(session, anna) is CaregiverStatus.ACTIVE


@pytest.mark.db
def test_the_end_of_a_job_does_not_wake_a_suspended_caregiver(
    client,  # noqa: F811
    session,  # noqa: F811
    operator,  # noqa: F811
    anna,
) -> None:
    match = _sent(session, anna)
    assert _accept(client, match.id).status_code == 200
    session.expire_all()
    anna.status = CaregiverStatus.SUSPENDED
    session.commit()
    ended = client.post(f"/matches/{match.id}/follow-up", json={"status": "ended"})
    assert ended.status_code == 200, ended.text
    assert _status(session, anna) is CaregiverStatus.SUSPENDED
    assert commitments_of(session, [anna.id]) == {}


@pytest.mark.db
def test_two_families_at_the_same_moment(client, session, operator, anna) -> None:  # noqa: F811
    matches = [_sent(session, anna).id, _sent(session, anna).id]
    with ThreadPoolExecutor(2) as pool:
        answers = list(pool.map(lambda match_id: _accept(client, match_id).status_code, matches))
    assert sorted(answers) == [200, 409]
    assert len(commitments_of(session, [anna.id])[anna.id]) == 1


@pytest.mark.db
def test_a_taken_caregiver_is_an_alternative_that_says_why(
    client,  # noqa: F811
    session,  # noqa: F811
    operator,  # noqa: F811
    anna,
) -> None:
    assert _accept(client, _sent(session, anna).id).status_code == 200
    # The only active caregiver, at home of the person: her commitment is the only difference.
    others = select(Caregiver.id).where(
        Caregiver.status == CaregiverStatus.ACTIVE, Caregiver.id != anna.id
    )
    hidden = list(session.scalars(others))
    match = _sent(session, anna, weekdays=[1])
    request = session.get_one(CareRequest, match.request_id)
    request.needs_driver = False
    request.care_recipient.functional_needs = []
    request.care_recipient.pets_at_home = False
    request.care_recipient.smoking_ok = True
    request.care_recipient.municipality_code = anna.municipality_code
    for name in ("street", "lat", "lon"):
        setattr(request.care_recipient, name, None)
        setattr(anna, name, None)
    session.execute(
        update(Caregiver).where(Caregiver.id.in_(hidden)).values(status=CaregiverStatus.SUSPENDED)
    )
    session.flush()
    try:
        found = find_alternatives(session, request.id)
        assert found.matching_now == 0
        [alternative] = found.alternatives
        assert alternative.caregiver_id == anna.id
        [difference] = alternative.differences
        assert difference.filter is HardFilter.SCHEDULE_OVERLAP
        assert difference.offered_it == "già impegnata Lun, Mer, 09:00-12:00"
    finally:
        session.rollback()


@pytest.mark.db
def test_the_audit_keeps_the_real_change_of_status(client, session, operator, anna) -> None:  # noqa: F811
    match = _sent(session, anna)
    assert _accept(client, match.id).status_code == 200
    row = session.scalars(
        select(AuditLog).where(
            AuditLog.entity_id == str(match.id), AuditLog.action == "match.outcome_recorded"
        )
    ).one()
    assert row.details["caregiver_to_status"] == "active"

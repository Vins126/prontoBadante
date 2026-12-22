"""The hours a caregiver has already given to a family (#99).

A commitment is a `placed` request with its accepted match: days, hours and period are the ones of
the request, which cannot change while it is placed. Nothing is stored twice, and closing the
request at the end of the placement frees the hours.
"""

import uuid
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from datetime import date, time, timedelta
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.matching.outcome_errors import MatchTransitionConflictError
from app.models import Caregiver, CareRequest, Match, MatchCandidate
from app.models.enums import AvailabilityType, CaregiverStatus, MatchOutcome, RequestStatus

# Between the end of a job and the start of the next one, whatever the distance.
TRAVEL_MINUTES = 30
# A shorter gap is not worth a job: with nothing longer left she is `busy`.
MIN_FREE_MINUTES = 60

HOURS_TAKEN = "caregiver already works in these hours: pick another"

_DAY = 24 * 60
# A shift can end the day after it starts: only starts at most two days apart can meet.
_SHIFTS = range(-2, 3)


class Work(Protocol):
    """Days, hours and period of a request or of a commitment."""

    @property
    def care_type(self) -> AvailabilityType: ...
    @property
    def weekdays(self) -> frozenset[int]: ...
    @property
    def start_time(self) -> time | None: ...
    @property
    def end_time(self) -> time | None: ...
    @property
    def start_date(self) -> date: ...
    @property
    def end_date(self) -> date | None: ...


class Window(Protocol):
    """An availability window, from the database or from `filters.Slot`."""

    @property
    def type(self) -> AvailabilityType: ...
    @property
    def weekdays(self) -> Collection[int]: ...
    @property
    def start_time(self) -> time | None: ...
    @property
    def end_time(self) -> time | None: ...
    @property
    def available_until(self) -> date | None: ...


@dataclass(frozen=True)
class Commitment:
    care_type: AvailabilityType
    weekdays: frozenset[int]
    start_date: date
    start_time: time | None = None
    end_time: time | None = None
    end_date: date | None = None

    @classmethod
    def from_model(cls, r: CareRequest) -> "Commitment":
        return cls(
            care_type=r.care_type,
            weekdays=frozenset(r.weekdays),
            start_date=r.start_date,
            start_time=r.start_time,
            end_time=r.end_time,
            end_date=r.end_date,
        )


def minutes_window(start: time | None, end: time | None) -> tuple[int, int]:
    """Minutes from midnight; a window ending at or before its start crosses midnight.

    Without hours (live-in) it is the whole day.
    """
    if start is None or end is None:
        return 0, _DAY
    s, e = start.hour * 60 + start.minute, end.hour * 60 + end.minute
    return s, e if e > s else e + _DAY


def _weekday(day: int, shift: int) -> int:
    return (day - 1 + shift) % 7 + 1


def _hours(work: Work) -> tuple[int, int]:
    """Whoever lives in is there all day, whatever hours were written."""
    if work.care_type is AvailabilityType.LIVE_IN:
        return 0, _DAY
    return minutes_window(work.start_time, work.end_time)


def _has_weekday(weekday: int, first: date, last: date | None) -> bool:
    """Is there a day `weekday` between the two dates, both included?"""
    day = first + timedelta(days=(weekday - first.isoweekday()) % 7)
    return last is None or day <= last


def overlaps(a: Work, b: Work) -> bool:
    """Do two jobs ever meet, on a real date, counting the time to go from one to the other?"""
    a_start, a_end = _hours(a)
    b_start, b_end = _hours(b)
    for shift in _SHIFTS:  # b starts `shift` days after a
        gap = shift * _DAY
        if not (a_start < b_end + gap + TRAVEL_MINUTES and b_start + gap < a_end + TRAVEL_MINUTES):
            continue
        # The days on which `a` can start so that `b` starts `shift` days later.
        days = timedelta(days=shift)
        first = max(a.start_date, b.start_date - days)
        ends = [a.end_date, b.end_date - days if b.end_date else None]
        last = min((e for e in ends if e is not None), default=None)
        if any(
            _weekday(day, shift) in b.weekdays and _has_weekday(day, first, last)
            for day in a.weekdays
        ):
            return True
    return False


def _longest_gap(start: int, end: int, taken: Iterable[tuple[int, int]]) -> int:
    longest, free_from = 0, start
    for s, e in sorted(taken):
        longest = max(longest, min(s, end) - free_from)
        free_from = max(free_from, e)
    return max(longest, end - free_from)


def has_time_left(windows: Iterable[Window], commitments: Sequence[Commitment]) -> bool:
    """Is any weekly window still open for at least an hour?

    A commitment that ends before the window does leaves her free afterwards.
    """
    for window in windows:
        until = window.available_until
        lasting = [
            c
            for c in commitments
            if c.end_date is None or (until is not None and c.end_date >= until)
        ]
        if window.type is AvailabilityType.LIVE_IN:
            if not lasting:
                return True
            continue
        start, end = minutes_window(window.start_time, window.end_time)
        for day in window.weekdays:
            taken = [
                (s + shift * _DAY - TRAVEL_MINUTES, e + shift * _DAY + TRAVEL_MINUTES)
                for c in lasting
                for s, e in [_hours(c)]
                for shift in _SHIFTS
                if _weekday(day, shift) in c.weekdays
            ]
            if _longest_gap(start, end, taken) >= MIN_FREE_MINUTES:
                return True
    return False


def is_busy(windows: Iterable[Window], commitments: Sequence[Commitment]) -> bool:
    """`busy` is for who lives with a family, or has no time left for another one."""
    if any(c.care_type is AvailabilityType.LIVE_IN for c in commitments):
        return True
    return bool(commitments) and not has_time_left(windows, commitments)


def commitments_of(
    session: Session, caregiver_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, tuple[Commitment, ...]]:
    """Only caregivers with a commitment are in the result. The first to start comes first."""
    rows = session.execute(
        select(MatchCandidate.caregiver_id, CareRequest)
        .join(Match, Match.selected_candidate_id == MatchCandidate.id)
        .join(CareRequest, CareRequest.id == Match.request_id)
        .where(
            CareRequest.status == RequestStatus.PLACED,
            Match.outcome == MatchOutcome.ACCEPTED,
            MatchCandidate.caregiver_id.in_(caregiver_ids),
        )
        .order_by(CareRequest.start_date, CareRequest.id)
    )
    found: dict[uuid.UUID, tuple[Commitment, ...]] = {}
    for caregiver_id, request in rows:
        found[caregiver_id] = (*found.get(caregiver_id, ()), Commitment.from_model(request))
    return found


def ensure_free(session: Session, caregiver_id: uuid.UUID, request: CareRequest) -> None:
    """Two families cannot get the same hours. Call it with the caregiver row locked."""
    work = Commitment.from_model(request)
    if any(
        overlaps(work, c) for c in commitments_of(session, [caregiver_id]).get(caregiver_id, ())
    ):
        raise MatchTransitionConflictError(HOURS_TAKEN)


def update_status(session: Session, caregiver: Caregiver) -> None:
    """`busy` or `active`, after a placement or her availability changed. Lock her row first.

    A suspended caregiver stays suspended: an operator decided it.
    """
    if caregiver.status not in (CaregiverStatus.ACTIVE, CaregiverStatus.BUSY):
        return
    session.flush()
    commitments = commitments_of(session, [caregiver.id]).get(caregiver.id, ())
    busy = is_busy(caregiver.availabilities, commitments)
    caregiver.status = CaregiverStatus.BUSY if busy else CaregiverStatus.ACTIVE

# ruff: noqa: F401, F811 - the fixtures imported below are also arguments
"""Another caregiver for the same family (#108)."""

import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import daily
from app.families.closing import close_request
from app.families.replacement import consent_still_holds, end_finished_replacements
from app.matching.alternatives import ActiveCaregivers, find_alternatives
from app.matching.commitments import commitments_of
from app.matching.declined import left_out
from app.models import AuditLog, Caregiver, CareRecipient, CareRequest, Match, User
from app.models.enums import (
    AvailabilityType,
    CaregiverStatus,
    CloseReason,
    FollowUpStatus,
    ReplacementType,
    RequestStatus,
)
from app.retention import erase_request
from tests.test_commitments import _accept, _sent, anna
from tests.test_match_decision import client, operator, seeded, session
from tests.test_requests_queue import make_request

pytestmark = pytest.mark.db

TODAY = datetime.now(daily.ROME).date()
MONDAY = TODAY + timedelta(days=7 - TODAY.weekday() + 7)
PERIOD = {"start": MONDAY.isoformat(), "end": (MONDAY + timedelta(days=13)).isoformat()}
TEMPORARY = {"type": "temporary", "period": PERIOD}
PERMANENT = {"type": "permanent", "period": {"start": MONDAY.isoformat(), "end": None}}


def _placed(client: TestClient, session: Session, caregiver: Caregiver, **kw: Any) -> CareRequest:
    match = _sent(session, caregiver, **kw)
    request = session.get_one(CareRequest, match.request_id)
    request.consent_confirmed_at = datetime.now(UTC) - timedelta(days=30)
    session.commit()
    r = _accept(client, match.id)
    assert r.status_code == 200, r.text
    session.expire_all()
    return request


def _replace(client: TestClient, request: CareRequest, body: dict[str, Any]) -> Any:
    return client.post(f"/requests/{request.id}/replacement", json=body)


def _created(client: TestClient, session: Session, request: CareRequest, body: Any) -> CareRequest:
    r = _replace(client, request, body)
    assert r.status_code == 201, r.text
    session.expire_all()
    return session.get_one(CareRequest, uuid.UUID(r.json()["id"]))


def _open_everything(session: Session) -> None:
    """The requests of the module are shared: whatever is placed is closed first."""
    for request in session.scalars(
        select(CareRequest).where(CareRequest.status == RequestStatus.PLACED)
    ):
        request.status = RequestStatus.CLOSED
    session.commit()


@pytest.fixture(autouse=True)
def clean(session: Session, operator: User) -> None:
    _open_everything(session)


def test_a_temporary_replacement(client, session, operator, anna) -> None:
    first = _placed(client, session, anna)
    before = {c.key: getattr(first, c.key) for c in CareRequest.__mapper__.column_attrs}
    second = _created(client, session, first, TEMPORARY)

    # The consent is recent: the search can start at once.
    assert second.status is RequestStatus.IN_REVIEW
    assert second.consent_confirmed_at == first.consent_confirmed_at
    assert (second.replaces_request_id, second.replacement_type) == (
        first.id,
        ReplacementType.TEMPORARY,
    )
    assert second.assigned_operator_id == operator.id
    assert (second.weekdays, second.start_time) == (first.weekdays, first.start_time)
    assert (second.start_date, second.end_date) == (MONDAY, MONDAY + timedelta(days=13))
    assert second.requester_id == first.requester_id
    assert second.care_recipient.functional_needs == first.care_recipient.functional_needs

    # The first one is as it was, and she still has her hours.
    session.expire_all()
    assert before == {c.key: getattr(first, c.key) for c in CareRequest.__mapper__.column_attrs}
    assert anna.id in commitments_of(session, [anna.id])
    # Editing the new one does not rewrite it.
    assert second.care_recipient_id != first.care_recipient_id

    # She is neither searched nor offered as an alternative, even with free hours.
    first.status = RequestStatus.CLOSED
    session.commit()
    assert left_out(session, second.id) == {anna.id}
    assert left_out(session, first.id) == frozenset()
    kept = ActiveCaregivers(session).compare(second)[1]
    assert anna.id not in {x.caregiver.id for x in [*kept.kept, *kept.excluded]}
    offered = find_alternatives(session, second.id).alternatives
    assert anna.id not in {a.caregiver_id for a in offered}

    # The pages say it, on both sides.
    a = client.get(f"/requests/{first.id}").json()
    assert a["can_be_replaced"] is True
    assert [(r["id"], r["type"]) for r in a["replacements"]] == [(str(second.id), "temporary")]
    b = client.get(f"/requests/{second.id}").json()
    assert (b["can_be_replaced"], b["replaces_request_id"]) == (False, str(first.id))
    for request, action in (
        (first, "request.replacement_started"),
        (second, "request.created_as_replacement"),
    ):
        entries = client.get(f"/requests/{request.id}/diary").json()["entries"]
        assert (action, "temporary") in [(e["action"], e["value"]) for e in entries]


def test_the_last_day_frees_the_hours_of_the_substitute(client, session, operator, anna) -> None:
    first = _placed(client, session, anna)
    second = _created(client, session, first, TEMPORARY)
    substitute = _another(session, anna)
    match = _sent(session, substitute)
    taken = session.get_one(CareRequest, match.request_id)
    match.request_id = second.id
    taken.status = RequestStatus.IN_REVIEW
    second.status = RequestStatus.OUTCOME_SENT
    session.commit()
    assert _accept(client, match.id).status_code == 200
    assert substitute.id in commitments_of(session, [substitute.id])

    last = second.end_date
    assert last is not None
    assert end_finished_replacements(session, last) == 0
    assert end_finished_replacements(session, last + timedelta(days=1)) == 1
    assert end_finished_replacements(session, last + timedelta(days=1)) == 0
    session.expire_all()
    assert (second.status, match.follow_up_status) == (RequestStatus.CLOSED, FollowUpStatus.ENDED)
    assert substitute.status is CaregiverStatus.ACTIVE
    assert commitments_of(session, [substitute.id]) == {}
    # The one who comes back never stopped.
    assert first.status is RequestStatus.PLACED
    assert anna.id in commitments_of(session, [anna.id])
    row = session.scalars(
        select(AuditLog).where(
            AuditLog.entity_id == str(match.id), AuditLog.action == "match.follow_up_recorded"
        )
    ).one()
    assert (row.actor_kind, row.details["follow_up_status"]) == ("system", "ended")


def test_only_temporary_ones_end_by_themselves(client, session, operator, anna) -> None:
    first = _placed(client, session, anna, end_date=MONDAY + timedelta(days=30))
    assert end_finished_replacements(session, MONDAY + timedelta(days=90)) == 0
    session.expire_all()
    assert first.status is RequestStatus.PLACED


def _another(session: Session, like: Caregiver) -> Caregiver:
    """A second caregiver with the same hours."""
    from app.models import Availability

    slot = like.availabilities[0]
    fields = ("birth_date", "gender", "phone", "municipality_code", "max_distance_km")
    other = Caregiver(
        **{name: getattr(like, name) for name in fields},
        first_name="Sara",
        last_name="Sostituta",
        email=f"s-{uuid.uuid4().hex[:8]}@example.org",
        status=CaregiverStatus.ACTIVE,
        availabilities=[
            Availability(
                type=slot.type,
                weekdays=list(slot.weekdays),
                start_time=slot.start_time,
                end_time=slot.end_time,
                available_from=slot.available_from,
            )
        ],
    )
    session.add(other)
    session.commit()
    return other


def test_what_is_refused(client, session, operator, anna) -> None:
    first = _placed(client, session, anna)
    no_end = {"type": "temporary", "period": {"start": MONDAY.isoformat(), "end": None}}
    yesterday = (TODAY - timedelta(days=1)).isoformat()
    past = {"type": "permanent", "period": {"start": yesterday, "end": None}}
    before = session.scalar(select(func.count()).select_from(CareRecipient))
    assert _replace(client, first, no_end).status_code == 422
    assert _replace(client, first, past).status_code == 422
    assert _replace(client, first, {"type": "other", "period": PERIOD}).status_code == 422
    assert client.post(f"/requests/{uuid.uuid4()}/replacement", json=PERMANENT).status_code == 404
    assert before == session.scalar(select(func.count()).select_from(CareRecipient))

    never_placed = make_request(session, status=RequestStatus.CLOSED)
    assert _replace(client, never_placed, PERMANENT).status_code == 409

    # One search at a time; after it is over, another can start.
    second = _created(client, session, first, TEMPORARY)
    assert _replace(client, first, PERMANENT).status_code == 409
    close_request(session, second.id, CloseReason.NO_LONGER_NEEDED, operator)
    first.status = RequestStatus.CLOSED
    session.commit()
    # Who has left does not come back.
    assert _replace(client, first, TEMPORARY).status_code == 409
    third = _created(client, session, first, PERMANENT)
    assert third.end_date is None


def test_who_replaced_whom_goes_back_to_the_first(client, session, operator, anna) -> None:
    first = _placed(client, session, anna)
    second = _created(client, session, first, PERMANENT)
    sara = _another(session, anna)
    match = _sent(session, sara)
    session.get_one(CareRequest, match.request_id).status = RequestStatus.IN_REVIEW
    match.request_id = second.id
    second.status = RequestStatus.OUTCOME_SENT
    session.commit()
    assert _accept(client, match.id).status_code == 200
    third = _created(client, session, second, PERMANENT)
    assert left_out(session, third.id) == {anna.id, sara.id}


@pytest.mark.parametrize(
    ("confirmed", "holds"),
    [("2026-03-02T10:00:00+00:00", True), ("2026-03-01T10:00:00+00:00", False), (None, False)],
)
def test_consent_lasts_twelve_months(session, confirmed: str | None, holds: bool) -> None:
    moment = datetime.fromisoformat(confirmed) if confirmed else None
    request = make_request(session, consent_confirmed_at=moment)
    now = datetime(2027, 3, 1, 9, tzinfo=UTC)
    assert consent_still_holds(session, request, now) is holds


def test_a_withdrawn_or_old_consent_is_asked_again(client, session, operator, anna) -> None:
    first = _placed(client, session, anna)
    other = make_request(session, status=RequestStatus.IN_REVIEW)
    other.requester.email = first.requester.email.upper()
    session.commit()
    close_request(session, other.id, CloseReason.CONSENT_WITHDRAWN, operator)
    second = _created(client, session, first, TEMPORARY)
    assert (second.status, second.consent_confirmed_at) == (RequestStatus.SUBMITTED, None)
    assert client.post(f"/requests/{second.id}/matches").status_code == 409
    assert client.post(f"/requests/{second.id}/consent-confirmation").status_code == 200


def test_erasing_the_first_leaves_the_second(client, session, operator, anna) -> None:
    first = _placed(client, session, anna)
    second = _created(client, session, first, PERMANENT)
    first.status = RequestStatus.CLOSED
    session.commit()
    second_id = second.id
    assert erase_request(session, first.id)
    session.commit()
    left = session.get_one(CareRequest, second_id)
    assert left.replaces_request_id is None
    assert left.requester.email and left.care_recipient.first_name


@pytest.mark.parametrize("role", ["caregiver", None])
def test_only_for_staff(client, session, role: str | None) -> None:
    from app.main import app
    from app.models.enums import Role
    from app.security import current_user

    app.dependency_overrides.clear()
    if role:
        app.dependency_overrides[current_user] = lambda: User(
            id=uuid.uuid4(), role=Role.CAREGIVER, is_active=True, totp_enabled=True
        )
    r = client.post(f"/requests/{uuid.uuid4()}/replacement", json=PERMANENT)
    assert r.status_code == (403 if role else 401)

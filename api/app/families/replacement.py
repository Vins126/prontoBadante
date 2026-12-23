"""Another caregiver for a family whose caregiver is away or has left (#108).

A replacement is a new request with a copy of the needs, linked to the first one, which keeps its
matches, answers and diary. The person cared for is copied too: editing the new request must not
rewrite the old one.
"""

import logging
import uuid
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from fastapi import Request
from sqlalchemy import exists, func, inspect, select
from sqlalchemy.orm import Session

from app.audit import audit
from app.families.follow_up import RequestConflictError
from app.families.service import FamilyRequestValidationError, validate_care_terms
from app.matching.commitments import update_status
from app.models import (
    AuditLog,
    Caregiver,
    CareRecipient,
    CareRequest,
    Match,
    MatchCandidate,
    Requester,
    User,
)
from app.models.enums import (
    CloseReason,
    FollowUpStatus,
    MatchOutcome,
    ReplacementType,
    RequestStatus,
)
from app.schemas.common import Schedule
from app.schemas.requests import ReplacementIn, ReplacementOut

log = logging.getLogger(__name__)

STARTED_ACTION = "request.replacement_started"
CREATED_ACTION = "request.created_as_replacement"
CONSENT_MONTHS = 12

_ROME = ZoneInfo("Europe/Rome")
_AFTER_PLACEMENT = (RequestStatus.PLACED, RequestStatus.CLOSED)
_SETTLED = (RequestStatus.PLACED, RequestStatus.CLOSED, RequestStatus.CANCELLED)
_COPIED = (
    "requester_id",
    "care_type",
    "weekdays",
    "start_time",
    "end_time",
    "private_room_available",
    "needs_driver",
    "intimate_care_gender_preference",
    "free_text",
    "consent_declared_at",
)


def was_placed(session: Session, request: CareRequest) -> bool:
    """A placement that goes on or has ended, whoever the caregiver was."""
    return request.status in _AFTER_PLACEMENT and bool(
        session.scalar(
            select(
                exists().where(
                    Match.request_id == request.id, Match.outcome == MatchOutcome.ACCEPTED
                )
            )
        )
    )


def replacements_of(session: Session, request_id: uuid.UUID) -> list[ReplacementOut]:
    rows = session.scalars(
        select(CareRequest)
        .where(CareRequest.replaces_request_id == request_id)
        .order_by(CareRequest.created_at, CareRequest.id)
    )
    return [
        ReplacementOut(
            id=r.id,
            status=r.status,
            type=r.replacement_type,
            start=r.start_date,
            end=r.end_date,
        )
        for r in rows
        if r.replacement_type is not None
    ]


def _years_later(day: date) -> date:
    try:
        return day.replace(year=day.year + CONSENT_MONTHS // 12)
    except ValueError:  # 29 February
        return day.replace(year=day.year + CONSENT_MONTHS // 12, day=28)


def consent_still_holds(session: Session, request: CareRequest, now: datetime) -> bool:
    """Confirmed less than 12 months ago and never withdrawn since, on any request of the family."""
    confirmed = request.consent_confirmed_at
    if confirmed is None:
        return False
    if now.astimezone(_ROME).date() >= _years_later(confirmed.astimezone(_ROME).date()):
        return False
    same_family = select(CareRequest.id).join(CareRequest.requester)
    same_family = same_family.where(func.lower(Requester.email) == request.requester.email.lower())
    ids = [str(i) for i in session.scalars(same_family)]
    withdrawn = exists().where(
        AuditLog.entity_id.in_(ids),
        AuditLog.action.in_(["request.closed", "request.cancelled"]),
        AuditLog.details["reason"].as_string() == CloseReason.CONSENT_WITHDRAWN.value,
        AuditLog.at >= confirmed,
    )
    return not session.scalar(select(withdrawn))


def _copy_of(recipient: CareRecipient) -> CareRecipient:
    names = [c.key for c in inspect(CareRecipient).column_attrs if c.key != "id"]
    return CareRecipient(**{name: getattr(recipient, name) for name in names})


def start_replacement(
    session: Session,
    request_id: uuid.UUID,
    body: ReplacementIn,
    actor: User,
    request: Request | None = None,
    now: datetime | None = None,
) -> CareRequest:
    moment = now or datetime.now(UTC)
    first = session.get(CareRequest, request_id, with_for_update=True)
    if first is None:
        raise LookupError(f"care request {request_id} not found")
    if not was_placed(session, first):
        raise RequestConflictError("only a placement can have a replacement")
    temporary = body.type is ReplacementType.TEMPORARY
    if temporary and first.status is not RequestStatus.PLACED:
        raise RequestConflictError("the placement has ended: the replacement is permanent")
    if temporary and body.period.end is None:
        raise FamilyRequestValidationError("a temporary replacement needs an end")
    validate_care_terms(
        first.care_type,
        Schedule(
            weekdays=list(first.weekdays), start_time=first.start_time, end_time=first.end_time
        ),
        body.period,
        first.private_room_available,
        today=moment.astimezone(_ROME).date(),
    )
    # The lock on the first request keeps out a second operator with the same idea.
    looking = exists().where(
        CareRequest.replaces_request_id == first.id, CareRequest.status.not_in(_SETTLED)
    )
    if session.scalar(select(looking)):
        raise RequestConflictError("a replacement is already being looked for")

    recipient = _copy_of(first.care_recipient)
    session.add(recipient)
    session.flush()
    holds = consent_still_holds(session, first, moment)
    created = CareRequest(
        **{name: getattr(first, name) for name in _COPIED},
        care_recipient_id=recipient.id,
        start_date=body.period.start,
        end_date=body.period.end,
        replaces_request_id=first.id,
        replacement_type=body.type,
        status=RequestStatus.IN_REVIEW if holds else RequestStatus.SUBMITTED,
        consent_confirmed_at=first.consent_confirmed_at if holds else None,
        consent_confirmed_by=first.consent_confirmed_by if holds else None,
        assigned_operator_id=actor.id,
    )
    session.add(created)
    session.flush()
    for action, about, other in (
        (STARTED_ACTION, first.id, created.id),
        (CREATED_ACTION, created.id, first.id),
    ):
        audit(
            session,
            actor,
            action,
            "care_request",
            str(about),
            request,
            type=body.type.value,
            other_request_id=str(other),
        )
    session.commit()
    return created


def end_finished_replacements(session: Session, today: date) -> int:
    """The day after the last one, a temporary placement ends by itself and frees her hours."""
    due = session.scalars(
        select(CareRequest.id)
        .where(
            CareRequest.status == RequestStatus.PLACED,
            CareRequest.replacement_type == ReplacementType.TEMPORARY,
            CareRequest.end_date < today,
        )
        .order_by(CareRequest.id)
    ).all()
    session.commit()
    ended = 0
    for request_id in due:
        ended += _end(session, request_id, today)
        session.commit()
    return ended


def _end(session: Session, request_id: uuid.UUID, today: date) -> bool:
    # Same order of locks as the follow-up an operator records.
    care_request = session.get(
        CareRequest, request_id, with_for_update=True, populate_existing=True
    )
    if (
        care_request is None
        or care_request.status is not RequestStatus.PLACED
        or care_request.end_date is None
        or care_request.end_date >= today
    ):
        return False
    match = session.scalar(
        select(Match)
        .where(Match.request_id == request_id, Match.outcome == MatchOutcome.ACCEPTED)
        .with_for_update()
    )
    care_request.status = RequestStatus.CLOSED
    if match is None:
        return True
    match.follow_up_status = FollowUpStatus.ENDED
    match.follow_up_at = datetime.now(UTC)
    caregiver = session.scalar(
        select(Caregiver)
        .join(MatchCandidate, MatchCandidate.caregiver_id == Caregiver.id)
        .where(MatchCandidate.id == match.selected_candidate_id)
        .with_for_update(of=Caregiver)
    )
    if caregiver is not None:
        update_status(session, caregiver)
    audit(
        session,
        None,
        "match.follow_up_recorded",
        "match",
        str(match.id),
        request_id=str(request_id),
        caregiver_id=str(caregiver.id) if caregiver else None,
        follow_up_status=FollowUpStatus.ENDED.value,
    )
    return True

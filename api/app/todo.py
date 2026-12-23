"""What an operator should not forget today (#101). Computed when the page opens, never stored."""

from datetime import UTC, date, datetime, time, timedelta

from fastapi import Request
from sqlalchemy import Select, case, or_, select
from sqlalchemy.orm import Session

from app.audit import audit
from app.daily import ROME
from app.models import (
    Caregiver,
    CareRequest,
    Match,
    MatchCandidate,
    Qualification,
    Requester,
    User,
)
from app.models.enums import CaregiverStatus, MatchOutcome, RequestStatus
from app.schemas.todo import ExpiringQualification, FollowUpDue, TodoOut, UnansweredProposal

FOLLOW_UP_DAYS = 30
ANSWER_DAYS = 3
EXPIRY_DAYS = 60
_MAX_LISTED = 100


def _end_of(day: date) -> datetime:
    """The midnight in Rome that closes `day`: what happened before it happened by that day."""
    return datetime.combine(day + timedelta(days=1), time(), tzinfo=ROME)


def _proposals() -> Select[Match, CareRequest, Requester, Caregiver]:
    return (
        select(Match, CareRequest, Requester, Caregiver)
        .join(CareRequest, CareRequest.id == Match.request_id)
        .join(Requester, Requester.id == CareRequest.requester_id)
        .join(MatchCandidate, MatchCandidate.id == Match.selected_candidate_id)
        .join(Caregiver, Caregiver.id == MatchCandidate.caregiver_id)
        .limit(_MAX_LISTED)
    )


def _expiring(session: Session, today: date) -> list[ExpiringQualification]:
    rows = session.execute(
        select(Qualification, Caregiver)
        .join(Caregiver, Caregiver.id == Qualification.caregiver_id)
        .where(
            Caregiver.status.in_([CaregiverStatus.ACTIVE, CaregiverStatus.BUSY]),
            Qualification.verified_at.is_not(None),
        )
        .order_by(Qualification.expires_on, Qualification.id)
    ).all()
    limit = today + timedelta(days=EXPIRY_DAYS)
    # A renewed certificate is a new row of the same type: the old one needs nothing.
    lasting = {
        (q.caregiver_id, q.type) for q, _ in rows if q.expires_on is None or q.expires_on > limit
    }
    return [
        ExpiringQualification(
            caregiver_id=caregiver.id,
            caregiver_name=f"{caregiver.first_name} {caregiver.last_name}",
            type=q.type,
            expires_on=q.expires_on,
        )
        for q, caregiver in rows
        if q.expires_on is not None and (q.caregiver_id, q.type) not in lasting
    ][:_MAX_LISTED]


def list_todo(
    session: Session, user: User, request: Request, now: datetime | None = None
) -> TodoOut:
    today = (now or datetime.now(UTC)).astimezone(ROME).date()
    placed = session.execute(
        _proposals()
        .where(
            CareRequest.status == RequestStatus.PLACED,
            Match.outcome == MatchOutcome.ACCEPTED,
            Match.follow_up_status.is_(None),
            Match.outcome_at < _end_of(today - timedelta(days=FOLLOW_UP_DAYS)),
        )
        .order_by(Match.outcome_at, Match.id)
    ).all()
    # "Did not answer" is an attempt, not an answer: three days later it is time to try again.
    last_attempt = case(
        (Match.outcome == MatchOutcome.NO_ANSWER, Match.outcome_at), else_=Match.sent_at
    )
    silent = session.execute(
        _proposals()
        .add_columns(last_attempt)
        .where(
            CareRequest.status == RequestStatus.OUTCOME_SENT,
            or_(Match.outcome.is_(None), Match.outcome == MatchOutcome.NO_ANSWER),
            Match.family_accepted_at.is_(None),
            last_attempt < _end_of(today - timedelta(days=ANSWER_DAYS)),
        )
        .order_by(last_attempt, Match.id)
    ).all()
    result = TodoOut(
        follow_ups=[
            FollowUpDue(
                request_id=care.id,
                requester_name=f"{requester.first_name} {requester.last_name}",
                caregiver_name=f"{caregiver.first_name} {caregiver.last_name}",
                accepted_on=match.outcome_at.astimezone(ROME).date(),
            )
            for match, care, requester, caregiver in placed
            if match.outcome_at is not None
        ],
        unanswered_proposals=[
            UnansweredProposal(
                request_id=care.id,
                requester_name=f"{requester.first_name} {requester.last_name}",
                last_contact_on=contacted.astimezone(ROME).date(),
            )
            for _match, care, requester, _caregiver, contacted in silent
        ],
        expiring_qualifications=_expiring(session, today),
    )
    ids = [str(item.request_id) for item in result.follow_ups]
    ids += [str(item.request_id) for item in result.unanswered_proposals]
    ids += [str(item.caregiver_id) for item in result.expiring_qualifications]
    if ids:
        audit(session, user, "todo.listed", "todo", None, request, ids=ids)
        session.commit()
    return result

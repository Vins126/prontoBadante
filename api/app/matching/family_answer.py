"""The family answers a proposal from its own page, after a one-time code (#105).

A yes is only noted: the operator confirms it, and the placement starts then. A no is the same
answer an operator would record on the phone. Lock order as in `outcome.py`.
"""

import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import Request
from sqlalchemy import Select, select
from sqlalchemy.orm import Session, selectinload

from app.audit import audit_family
from app.matching.outcome import record_match_outcome
from app.matching.outcome_errors import MatchNotFoundError, MatchTransitionConflictError
from app.models import Caregiver, CareRequest, Match, MatchCandidate
from app.models.enums import MatchOutcome, RequestStatus
from app.schemas.caregivers import AvailabilityIn
from app.schemas.common import Period, Schedule
from app.schemas.matching import OutcomeIn
from app.schemas.requests import FamilyProposalOut


def _open_match(request_id: uuid.UUID) -> Select[Match]:
    """The proposal sent and still without a final answer: at most one per request."""
    return (
        select(Match)
        .where(
            Match.request_id == request_id,
            Match.sent_at.is_not(None),
            Match.selected_candidate_id.is_not(None),
            Match.outcome.is_(None) | (Match.outcome == MatchOutcome.NO_ANSWER),
        )
        .order_by(Match.sent_at.desc())
        .limit(1)
    )


def view_proposal(session: Session, request_id: uuid.UUID) -> FamilyProposalOut:
    care_request = session.get(CareRequest, request_id)
    match = session.scalar(_open_match(request_id))
    if (
        care_request is None
        or care_request.status is not RequestStatus.OUTCOME_SENT
        or match is None
    ):
        raise MatchNotFoundError("no open proposal")
    caregiver = session.scalars(
        select(Caregiver)
        .join(MatchCandidate, MatchCandidate.caregiver_id == Caregiver.id)
        .where(MatchCandidate.id == match.selected_candidate_id)
        .options(selectinload(Caregiver.availabilities))
    ).one()
    slots = sorted(caregiver.availabilities, key=lambda a: (a.available_from, a.type.value))
    return FamilyProposalOut(
        caregiver_first_name=caregiver.first_name,
        availabilities=[
            AvailabilityIn(
                type=slot.type,
                schedule=Schedule(
                    weekdays=slot.weekdays, start_time=slot.start_time, end_time=slot.end_time
                ),
                period=Period(start=slot.available_from, end=slot.available_until),
            )
            for slot in slots
        ],
        operator_note=match.sent_note,
        accepted_at=match.family_accepted_at,
    )


def answer_proposal(
    session: Session,
    request_id: uuid.UUID,
    answer: Literal["accepted", "declined"],
    request: Request | None = None,
) -> CareRequest:
    """The first answer wins, whether it comes from the page or from the phone."""
    care_request = session.scalar(
        select(CareRequest)
        .where(CareRequest.id == request_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if care_request is None or care_request.status is not RequestStatus.OUTCOME_SENT:
        raise MatchTransitionConflictError("no open proposal")
    match = session.scalar(
        _open_match(request_id).with_for_update().execution_options(populate_existing=True)
    )
    if match is None or match.family_accepted_at is not None:
        raise MatchTransitionConflictError("no open proposal")
    if answer == "declined":
        record_match_outcome(
            session, match.id, OutcomeIn(outcome=MatchOutcome.DECLINED), None, request
        )
    else:
        match.family_accepted_at = datetime.now(UTC)
        audit_family(
            session,
            "match.family_accepted",
            "match",
            str(match.id),
            request,
            request_id=str(request_id),
        )
        session.commit()
    session.refresh(care_request)
    return care_request

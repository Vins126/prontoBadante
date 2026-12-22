"""Lane D (start, job, result) and lane E (operator decision, send, outcome)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.audit import audit
from app.db import get_session
from app.matching.criteria import SoftCriterion
from app.matching.declined import declined_caregivers
from app.matching.outcome import (
    MatchMailDeliveryError,
    MatchNotFoundError,
    MatchOutcomeValidationError,
    MatchTransitionConflictError,
    decide_match,
    record_match_follow_up,
    record_match_outcome,
    send_match_proposal,
)
from app.matching.service import MatchConflictError, create_match
from app.models import Caregiver, CareRequest, Job, Match
from app.models.enums import AvailabilityType, MatchStatus
from app.routers import PENDING
from app.schemas.matching import (
    CriterionScoreOut,
    DecisionIn,
    DeclinedCaregiverOut,
    FollowUpIn,
    JobOut,
    MatchCandidateOut,
    MatchOut,
    MatchStarted,
    MatchSummary,
    OutcomeIn,
    SendIn,
)
from app.security import StaffUser

router = APIRouter(tags=["matching"], responses=PENDING)
DbSession = Annotated[Session, Depends(get_session)]


def match_out(session: Session, match: Match) -> MatchOut:
    care_request = session.get_one(CareRequest, match.request_id)
    declined = declined_caregivers(session, match.request_id)
    ids = {c.caregiver_id for c in match.candidates} | declined
    names = {
        c.id: f"{c.first_name} {c.last_name}"
        for c in session.scalars(select(Caregiver).where(Caregiver.id.in_(ids)))
    }
    return MatchOut(
        id=match.id,
        request_id=match.request_id,
        status=match.status,
        model=match.model,
        prompt_version=match.prompt_version,
        weights_version=match.weights_version,
        candidates_after_filters=match.candidates_after_filters,
        candidates=[
            MatchCandidateOut(
                id=c.id,
                caregiver_id=c.caregiver_id,
                caregiver_display_name=names.get(c.caregiver_id, "?"),
                rank=c.rank,
                score_percent=c.score_percent,
                distance_km=c.distance_km,
                criterion_scores={
                    SoftCriterion(k): CriterionScoreOut.model_validate(v)
                    for k, v in c.criterion_scores.items()
                },
                strengths=list(c.strengths),
                weaknesses=list(c.weaknesses),
            )
            for c in match.candidates
        ],
        selected_candidate_id=match.selected_candidate_id,
        operator_note=match.operator_note,
        sent_channel=match.sent_channel,
        sent_at=match.sent_at,
        outcome=match.outcome,
        outcome_note=match.outcome_note,
        follow_up_status=match.follow_up_status,
        created_at=match.created_at,
        completed_at=match.completed_at,
        error=match.error,
        declined_caregivers=[
            DeclinedCaregiverOut(caregiver_id=i, caregiver_display_name=names.get(i, "?"))
            for i in sorted(declined, key=lambda i: names.get(i, "?"))
        ],
        missing_private_room=care_request.care_type is AvailabilityType.LIVE_IN
        and care_request.private_room_available is False,
    )


@router.post("/requests/{request_id}/matches", status_code=202)
def start_match(request_id: uuid.UUID, user: StaffUser, session: DbSession) -> MatchStarted:
    """Enqueues a `run_match` job; poll GET /jobs/{job_id} for progress."""
    try:
        match, job = create_match(session, request_id)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found") from exc
    except MatchConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    assert job is not None
    return MatchStarted(match_id=match.id, job_id=job.id)


@router.get("/jobs/{job_id}")
def get_job(job_id: uuid.UUID, user: StaffUser, session: DbSession) -> JobOut:
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    return JobOut.model_validate(job)


def _load_match(session: Session, match_id: uuid.UUID) -> Match | None:
    return session.scalar(
        select(Match).where(Match.id == match_id).options(selectinload(Match.candidates))
    )


@router.get("/matches/{match_id}")
def get_match(
    request: Request,
    response: Response,
    match_id: uuid.UUID,
    user: StaffUser,
    session: DbSession,
) -> MatchOut:
    """Scores and reasons can reveal care needs: a completed match writes an audit entry.

    A queued, running or failed one has nothing to show and is polled: no entry.
    """
    match = _load_match(session, match_id)
    if match is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Match not found")
    result = match_out(session, match)
    if match.status is MatchStatus.COMPLETED:
        audit(
            session,
            user,
            "match.viewed",
            "match",
            str(match.id),
            request,
            request_id=str(match.request_id),
        )
        session.commit()
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/requests/{request_id}/matches")
def list_matches_for_request(
    request_id: uuid.UUID, user: StaffUser, session: DbSession
) -> list[MatchSummary]:
    """Runs of a request, newest first. Open one for its scores and reasons."""
    if session.get(CareRequest, request_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")
    matches = session.scalars(
        select(Match).where(Match.request_id == request_id).order_by(Match.created_at.desc())
    ).all()
    return [MatchSummary.model_validate(m) for m in matches]


@router.post("/matches/{match_id}/decision")
def decide(
    request: Request,
    response: Response,
    match_id: uuid.UUID,
    body: DecisionIn,
    user: StaffUser,
    session: DbSession,
) -> MatchOut:
    try:
        match = decide_match(session, match_id, body, user, request)
    except MatchNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except MatchTransitionConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except MatchOutcomeValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    response.headers["Cache-Control"] = "no-store"
    return match_out(session, match)


@router.post("/matches/{match_id}/send")
def send_outcome(
    request: Request,
    response: Response,
    match_id: uuid.UUID,
    body: SendIn,
    user: StaffUser,
    session: DbSession,
) -> MatchOut:
    """Email to the family (MVP); `phone` just records that the operator called."""
    try:
        match = send_match_proposal(session, match_id, body, user, request)
    except MatchNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except MatchTransitionConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except MatchOutcomeValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    except MatchMailDeliveryError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    response.headers["Cache-Control"] = "no-store"
    return match_out(session, match)


@router.post("/matches/{match_id}/outcome")
def record_outcome(
    request: Request,
    response: Response,
    match_id: uuid.UUID,
    body: OutcomeIn,
    user: StaffUser,
    session: DbSession,
) -> MatchOut:
    try:
        match = record_match_outcome(session, match_id, body, user, request)
    except MatchNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except MatchTransitionConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except MatchOutcomeValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    response.headers["Cache-Control"] = "no-store"
    return match_out(session, match)


@router.post("/matches/{match_id}/follow-up")
def record_follow_up(
    request: Request,
    response: Response,
    match_id: uuid.UUID,
    body: FollowUpIn,
    user: StaffUser,
    session: DbSession,
) -> MatchOut:
    """30-day check on the relationship (post-MVP)."""
    try:
        match = record_match_follow_up(session, match_id, body, user, request)
    except MatchNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except MatchTransitionConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except MatchOutcomeValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    response.headers["Cache-Control"] = "no-store"
    return match_out(session, match)

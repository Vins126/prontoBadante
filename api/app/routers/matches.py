"""Lane D (start, job, result) and lane E (operator decision, send, outcome)."""

import uuid

from fastapi import APIRouter

from app.routers import PENDING, pending
from app.schemas.matching import (
    DecisionIn,
    FollowUpIn,
    JobOut,
    MatchOut,
    MatchStarted,
    OutcomeIn,
    SendIn,
)
from app.security import StaffUser

router = APIRouter(tags=["matching"], responses=PENDING)


@router.post("/requests/{request_id}/matches", status_code=202)
def start_match(request_id: uuid.UUID, user: StaffUser) -> MatchStarted:
    """Enqueues a `run_match` job; poll GET /jobs/{job_id} for progress."""
    pending("D3-matching-pipeline.md")


@router.get("/jobs/{job_id}")
def get_job(job_id: uuid.UUID, user: StaffUser) -> JobOut:
    pending("D3-matching-pipeline.md")


@router.get("/matches/{match_id}")
def get_match(match_id: uuid.UUID, user: StaffUser) -> MatchOut:
    pending("D3-matching-pipeline.md")


@router.get("/requests/{request_id}/matches")
def list_matches_for_request(request_id: uuid.UUID, user: StaffUser) -> list[MatchOut]:
    pending("D3-matching-pipeline.md")


@router.post("/matches/{match_id}/decision")
def decide(match_id: uuid.UUID, body: DecisionIn, user: StaffUser) -> MatchOut:
    pending("E3-match-card.md")


@router.post("/matches/{match_id}/send")
def send_outcome(match_id: uuid.UUID, body: SendIn, user: StaffUser) -> MatchOut:
    """Email to the family (MVP); `phone` just records that the operator called."""
    pending("E3-match-card.md")


@router.post("/matches/{match_id}/outcome")
def record_outcome(match_id: uuid.UUID, body: OutcomeIn, user: StaffUser) -> MatchOut:
    pending("E3-match-card.md")


@router.post("/matches/{match_id}/follow-up")
def record_follow_up(match_id: uuid.UUID, body: FollowUpIn, user: StaffUser) -> MatchOut:
    """30-day check on the relationship (post-MVP)."""
    pending("E3-match-card.md")

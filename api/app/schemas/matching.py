import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import Field

from app.matching.criteria import SoftCriterion
from app.models.enums import (
    ContactChannel,
    FollowUpStatus,
    JobStatus,
    MatchOutcome,
    MatchStatus,
)
from app.schemas.common import ApiModel


class CriterionScoreOut(ApiModel):
    score: int = Field(ge=1, le=5)
    reason: str


class MatchCandidateOut(ApiModel):
    id: uuid.UUID
    caregiver_id: uuid.UUID
    caregiver_display_name: str
    rank: int = Field(ge=1, le=3)
    score_percent: Decimal = Field(ge=0, le=100)
    distance_km: Decimal | None
    criterion_scores: dict[SoftCriterion, CriterionScoreOut]
    strengths: list[str]
    weaknesses: list[str]


class DeclinedCaregiverOut(ApiModel):
    caregiver_id: uuid.UUID
    caregiver_display_name: str


class MatchOut(ApiModel):
    id: uuid.UUID
    request_id: uuid.UUID
    status: MatchStatus
    model: str
    prompt_version: str
    weights_version: int
    candidates_after_filters: int | None
    candidates: list[MatchCandidateOut]
    selected_candidate_id: uuid.UUID | None
    operator_note: str | None
    sent_channel: ContactChannel | None
    sent_at: datetime | None
    outcome: MatchOutcome | None
    outcome_note: str | None = Field(
        description="Internal note on the family's last answer; kept while another is chosen"
    )
    follow_up_status: FollowUpStatus | None
    created_at: datetime
    completed_at: datetime | None
    error: str | None
    declined_caregivers: list[DeclinedCaregiverOut] = Field(
        description="Declined by the family for this request: left out of new searches"
    )
    missing_private_room: bool = Field(
        description="Live-in care without a private room: to be checked with the caregiver"
    )


class MatchSummary(ApiModel):
    """A run in the request's list: no scores or reasons, which can reveal care needs."""

    id: uuid.UUID
    status: MatchStatus
    sent_at: datetime | None
    outcome: MatchOutcome | None
    created_at: datetime


class MatchStarted(ApiModel):
    match_id: uuid.UUID
    job_id: uuid.UUID


class JobOut(ApiModel):
    id: uuid.UUID
    kind: str
    status: JobStatus
    progress: int = Field(ge=0, le=100)
    progress_message: str | None
    last_error: str | None


class DecisionIn(ApiModel):
    candidate_id: uuid.UUID
    note: str | None = Field(None, max_length=2000)


class SendIn(ApiModel):
    channel: ContactChannel
    message_it: str | None = Field(None, max_length=4000, description="Optional custom text")


class OutcomeIn(ApiModel):
    outcome: MatchOutcome
    note: str | None = None


class FollowUpIn(ApiModel):
    status: FollowUpStatus
    note: str | None = None

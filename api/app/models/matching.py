"""Match runs, their top-3 candidates, and the admin-configurable scoring weights."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    Double,
    ForeignKey,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, created_at, str_enum, uuid_pk
from app.models.enums import ContactChannel, FollowUpStatus, MatchOutcome, MatchStatus


class ScoringWeights(Base):
    """Versioned MCDA weights. Every match stores the version it used."""

    __tablename__ = "scoring_weights"

    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    weights: Mapped[dict[str, float]] = mapped_column(JSONB)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_at()


class Match(Base):
    __tablename__ = "matches"

    id: Mapped[uuid.UUID] = uuid_pk()
    request_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("care_requests.id"), index=True)
    status: Mapped[MatchStatus] = mapped_column(
        str_enum(MatchStatus, "match_status"), default=MatchStatus.QUEUED
    )
    model: Mapped[str] = mapped_column(String(120))
    prompt_version: Mapped[str] = mapped_column(String(40))
    weights_version: Mapped[int] = mapped_column(ForeignKey("scoring_weights.version"))
    candidates_after_filters: Mapped[int | None] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at()
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # operator decision
    selected_candidate_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("match_candidates.id", use_alter=True)
    )
    operator_note: Mapped[str | None] = mapped_column(Text)
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # the caregiver's word, asked before the family is contacted (#85)
    ask_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)  # open emailed question, one answer
    caregiver_asked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    caregiver_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # outcome sent to the family
    sent_channel: Mapped[ContactChannel | None] = mapped_column(
        str_enum(ContactChannel, "contact_channel")
    )
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_note: Mapped[str | None] = mapped_column(Text)  # what the family was told
    # A yes from the family's own page: the operator still has to confirm it.
    family_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[MatchOutcome | None] = mapped_column(str_enum(MatchOutcome, "match_outcome"))
    outcome_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outcome_note: Mapped[str | None] = mapped_column(Text)  # internal, on the last answer
    # 30-day follow-up
    follow_up_status: Mapped[FollowUpStatus | None] = mapped_column(
        str_enum(FollowUpStatus, "follow_up_status")
    )
    follow_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    follow_up_note: Mapped[str | None] = mapped_column(Text)

    candidates: Mapped[list["MatchCandidate"]] = relationship(
        back_populates="match",
        foreign_keys="MatchCandidate.match_id",
        order_by="MatchCandidate.rank",
        cascade="all, delete-orphan",
    )


class PastOutcome(Base):
    """What stays of a proposal after its request is erased: nothing that leads to a person."""

    __tablename__ = "past_outcomes"

    id: Mapped[uuid.UUID] = uuid_pk()
    year: Mapped[int] = mapped_column(SmallInteger)
    care_type: Mapped[str] = mapped_column(String(20))
    outcome: Mapped[str] = mapped_column(String(20))
    follow_up_status: Mapped[str | None] = mapped_column(String(20))
    rank: Mapped[int | None] = mapped_column(SmallInteger)
    criterion_scores: Mapped[dict[str, int]] = mapped_column(JSONB)  # {criterion: 1..5}
    model: Mapped[str] = mapped_column(String(120))
    prompt_version: Mapped[str] = mapped_column(String(40))
    weights_version: Mapped[int] = mapped_column(Integer)


class MatchCandidate(Base):
    __tablename__ = "match_candidates"

    id: Mapped[uuid.UUID] = uuid_pk()
    match_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), index=True
    )
    caregiver_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("caregivers.id"))
    rank: Mapped[int] = mapped_column(SmallInteger)  # 1..3
    score_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))  # computed by code, never LLM
    criterion_scores: Mapped[dict[str, object]] = mapped_column(
        JSONB
    )  # {criterion: {score, reason}}
    distance_km: Mapped[Decimal | None] = mapped_column(Numeric(6, 1))
    strengths: Mapped[list[str]] = mapped_column(JSONB, default=list)
    weaknesses: Mapped[list[str]] = mapped_column(JSONB, default=list)

    match: Mapped[Match] = relationship(back_populates="candidates", foreign_keys=[match_id])


class MatchScore(Base):
    """The scores of everybody the judge read, also beyond the first three (#109, #110).

    Numbers only: the reasons, which are sentences about a person, stay with who is proposed.
    """

    __tablename__ = "match_scores"

    match_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), primary_key=True
    )
    caregiver_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("caregivers.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    distance_km: Mapped[float] = mapped_column(Double)  # not rounded: it breaks ties
    # Years in the skills the request needs, it breaks the ties that are left. 0: older search.
    relevant_years: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    scores: Mapped[dict[str, int]] = mapped_column(JSONB)  # {criterion: 1..5}

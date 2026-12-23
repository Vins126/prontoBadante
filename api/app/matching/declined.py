"""Caregivers never proposed for a request: declined by the family, or the one to replace."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, CareRequest, Match, MatchCandidate
from app.models.enums import MatchOutcome

OUTCOME_ACTION = "match.outcome_recorded"


def declined_caregivers(session: Session, request_id: uuid.UUID) -> frozenset[uuid.UUID]:
    """Read from the audit log: a match keeps only its last answer, and a new choice clears it."""
    ids = session.scalars(
        select(AuditLog.details["caregiver_id"].as_string()).where(
            AuditLog.action == OUTCOME_ACTION,
            AuditLog.details["request_id"].as_string() == str(request_id),
            AuditLog.details["outcome"].as_string() == MatchOutcome.DECLINED.value,
        )
    )
    return frozenset(uuid.UUID(i) for i in ids if i)


def replaced_caregivers(session: Session, request_id: uuid.UUID) -> frozenset[uuid.UUID]:
    """Who already worked for this family in the requests this one replaces, back to the first."""
    chain = (
        select(CareRequest.replaces_request_id.label("id"))
        .where(CareRequest.id == request_id, CareRequest.replaces_request_id.is_not(None))
        .cte("replaced", recursive=True)
    )
    chain = chain.union(
        select(CareRequest.replaces_request_id).where(
            CareRequest.id == chain.c.id, CareRequest.replaces_request_id.is_not(None)
        )
    )
    return frozenset(
        session.scalars(
            select(MatchCandidate.caregiver_id)
            .join(Match, Match.selected_candidate_id == MatchCandidate.id)
            .where(Match.request_id.in_(select(chain.c.id)), Match.outcome == MatchOutcome.ACCEPTED)
        )
    )


def left_out(session: Session, request_id: uuid.UUID) -> frozenset[uuid.UUID]:
    return declined_caregivers(session, request_id) | replaced_caregivers(session, request_id)

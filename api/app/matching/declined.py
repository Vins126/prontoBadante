"""Caregivers a family has already declined: never proposed again for the same request."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog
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

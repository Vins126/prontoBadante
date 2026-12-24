"""Operator review of caregivers (spec B2).

The router stays thin: listing, detail audit, status transitions and
qualification verification live here. Every write is made under a row lock so
concurrent operators cannot both apply a review or verification.
"""

import uuid
from datetime import UTC, datetime

from fastapi import Request
from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.orm import Session, load_only

from app.audit import audit
from app.caregivers.service import (
    CAREGIVER_PROFILE,
    CAREGIVER_WITH_MUNICIPALITY,
    allows_activation,
    caregiver_out,
    caregiver_summary,
    qualification_out,
)
from app.models import Caregiver, Qualification, User
from app.models.enums import CaregiverStatus
from app.notices import Notice, tell_caregiver
from app.schemas.caregivers import (
    CaregiverOut,
    CaregiverReviewIn,
    CaregiverSummary,
    QualificationOut,
)
from app.schemas.common import Page

MAX_REVIEW_NOTE_LENGTH = 2000

# Only the transitions labelled B2 in docs/diagrams/states.md. Moving a
# caregiver to or from `busy` belongs to the placement flow (E3), not review.
_ALLOWED_TRANSITIONS: dict[CaregiverStatus, frozenset[CaregiverStatus]] = {
    CaregiverStatus.CANDIDATE: frozenset({CaregiverStatus.ACTIVE, CaregiverStatus.REJECTED}),
    CaregiverStatus.ACTIVE: frozenset({CaregiverStatus.SUSPENDED}),
    CaregiverStatus.BUSY: frozenset(),
    CaregiverStatus.SUSPENDED: frozenset({CaregiverStatus.ACTIVE}),
    CaregiverStatus.REJECTED: frozenset(),
}

_NOTICES: dict[tuple[CaregiverStatus, CaregiverStatus], Notice] = {
    (CaregiverStatus.CANDIDATE, CaregiverStatus.ACTIVE): Notice.APPROVED,
    (CaregiverStatus.CANDIDATE, CaregiverStatus.REJECTED): Notice.REJECTED,
    (CaregiverStatus.ACTIVE, CaregiverStatus.SUSPENDED): Notice.SUSPENDED,
    (CaregiverStatus.SUSPENDED, CaregiverStatus.ACTIVE): Notice.REACTIVATED,
}


class CaregiverReviewValidationError(ValueError):
    """The review request breaks a B2 rule (HTTP 422)."""


class CaregiverReviewConflictError(ValueError):
    """The requested status transition is not allowed (HTTP 409)."""


class CaregiverReviewNotFoundError(ValueError):
    """The caregiver does not exist (HTTP 404)."""


class QualificationNotFoundError(CaregiverReviewNotFoundError):
    """The qualification does not exist for this caregiver (HTTP 404)."""


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def list_caregivers(
    session: Session,
    *,
    status: CaregiverStatus | None,
    q: str | None,
    page: int,
    size: int,
) -> Page[CaregiverSummary]:
    if page < 1 or size < 1 or size > 100:
        raise CaregiverReviewValidationError("invalid pagination")
    if q is not None and "\x00" in q:
        raise CaregiverReviewValidationError("search query must not contain NUL characters")

    conditions: list[ColumnElement[bool]] = []
    if status is not None:
        conditions.append(Caregiver.status == status)

    search = " ".join(q.split()) if q else ""
    if search:
        pattern = f"%{_escape_like(search)}%"
        conditions.append(
            or_(
                Caregiver.first_name.ilike(pattern, escape="\\"),
                Caregiver.last_name.ilike(pattern, escape="\\"),
                (Caregiver.first_name + " " + Caregiver.last_name).ilike(pattern, escape="\\"),
                (Caregiver.last_name + " " + Caregiver.first_name).ilike(pattern, escape="\\"),
            )
        )

    total = session.scalar(select(func.count()).select_from(Caregiver).where(*conditions)) or 0
    offset = (page - 1) * size
    if offset >= total:
        # Also keeps an absurd page number away from PostgreSQL's OFFSET.
        return Page(items=[], total=total)

    rows = session.execute(
        CAREGIVER_WITH_MUNICIPALITY.options(
            load_only(
                Caregiver.id,
                Caregiver.first_name,
                Caregiver.last_name,
                Caregiver.municipality_code,
                Caregiver.status,
                Caregiver.skills_changed_at,
                Caregiver.created_at,
                raiseload=True,
            )
        )
        .where(*conditions)
        .order_by(Caregiver.created_at.desc(), Caregiver.id.desc())
        .offset(offset)
        .limit(size)
    )
    return Page(items=[caregiver_summary(caregiver, name) for caregiver, name in rows], total=total)


def get_caregiver(
    session: Session,
    caregiver_id: uuid.UUID,
    actor: User,
    request: Request | None = None,
) -> CaregiverOut:
    row = session.execute(
        CAREGIVER_PROFILE.where(Caregiver.id == caregiver_id).with_for_update(of=Caregiver)
    ).one_or_none()
    if row is None:
        raise CaregiverReviewNotFoundError("caregiver not found")
    caregiver, municipality_name = row

    # Build the response before committing the audit row: if either step
    # fails, staff do not receive the profile without an audit trail.
    result = caregiver_out(session, caregiver, municipality_name)
    audit(
        session,
        actor,
        "caregiver.viewed",
        "caregiver",
        str(caregiver.id),
        request,
        status=caregiver.status.value,
    )
    session.commit()
    return result


def _normalized_note(note: str | None) -> str | None:
    if note is None:
        return None
    if "\x00" in note:
        raise CaregiverReviewValidationError("review note must not contain NUL characters")
    if len(note) > MAX_REVIEW_NOTE_LENGTH:
        raise CaregiverReviewValidationError(
            f"review note must be at most {MAX_REVIEW_NOTE_LENGTH} characters"
        )
    return note.strip() or None


def review_caregiver(
    session: Session,
    caregiver_id: uuid.UUID,
    body: CaregiverReviewIn,
    actor: User,
    request: Request | None = None,
) -> CaregiverSummary:
    note = _normalized_note(body.note)
    row = session.execute(
        CAREGIVER_WITH_MUNICIPALITY.where(Caregiver.id == caregiver_id).with_for_update(
            of=Caregiver
        )
    ).one_or_none()
    if row is None:
        raise CaregiverReviewNotFoundError("caregiver not found")
    caregiver, municipality_name = row

    previous_status = caregiver.status
    if body.decision not in _ALLOWED_TRANSITIONS[previous_status]:
        raise CaregiverReviewConflictError(
            f"cannot move caregiver from {previous_status.value} to {body.decision.value}"
        )
    if body.decision is CaregiverStatus.ACTIVE and body.ccnl_level is None:
        raise CaregiverReviewValidationError("ccnl_level is required when approving a caregiver")
    if body.decision is not CaregiverStatus.ACTIVE and body.ccnl_level is not None:
        raise CaregiverReviewValidationError(
            "ccnl_level is only allowed when approving a caregiver"
        )

    if body.decision is CaregiverStatus.ACTIVE and not any(
        allows_activation(item) for item in caregiver.qualifications
    ):
        raise CaregiverReviewConflictError(
            "caregiver has no main qualification that is verified and not expired"
        )

    caregiver.status = body.decision
    if body.ccnl_level is not None:
        caregiver.ccnl_level = body.ccnl_level
    caregiver.reviewed_by = actor.id
    caregiver.reviewed_at = datetime.now(UTC)
    caregiver.review_note = note

    details: dict[str, object] = {
        "from_status": previous_status.value,
        "to_status": body.decision.value,
    }
    if body.ccnl_level is not None:
        details["ccnl_level"] = body.ccnl_level.value
    audit(
        session,
        actor,
        "caregiver.reviewed",
        "caregiver",
        str(caregiver.id),
        request,
        **details,
    )
    tell_caregiver(session, caregiver.id, _NOTICES[(previous_status, body.decision)])
    session.commit()
    return caregiver_summary(caregiver, municipality_name)


def _qualification_out(qualification: Qualification) -> QualificationOut:
    result = qualification_out(qualification)
    if result.verified_at is not None:
        # PostgreSQL returns timestamptz in the session timezone; keep the
        # first and idempotent-repeat responses byte-for-byte consistent.
        result.verified_at = result.verified_at.astimezone(UTC)
    return result


def verify_qualification(
    session: Session,
    caregiver_id: uuid.UUID,
    qualification_id: uuid.UUID,
    actor: User,
    request: Request | None = None,
) -> QualificationOut:
    qualification = session.scalar(
        select(Qualification)
        .where(
            Qualification.id == qualification_id,
            Qualification.caregiver_id == caregiver_id,
        )
        .with_for_update()
    )
    if qualification is None:
        raise QualificationNotFoundError("qualification not found")

    if qualification.verified_at is not None:
        # Idempotent repeat: keep the first verifier and time, add no audit row.
        result = _qualification_out(qualification)
        session.rollback()
        return result

    qualification.verified_by = actor.id
    qualification.verified_at = datetime.now(UTC)
    audit(
        session,
        actor,
        "qualification.verified",
        "qualification",
        str(qualification.id),
        request,
        caregiver_id=str(caregiver_id),
    )
    session.commit()
    return _qualification_out(qualification)

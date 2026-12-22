"""Erasure asked by the person (art. 17 GDPR). The rows are erased by `app/retention.py`."""

import uuid

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import audit
from app.families.callbacks import forget_phone
from app.models import CareRequest, User
from app.models.enums import RequestStatus
from app.retention import StillInUseError, erase_caregiver, erase_request

_OVER = (RequestStatus.CLOSED, RequestStatus.CANCELLED)


def erase_request_now(
    session: Session, request_id: uuid.UUID, actor: User, request: Request | None = None
) -> bool:
    """False: it does not exist. An open request is closed first: a caregiver may be waiting."""
    row = session.scalar(
        select(CareRequest)
        .where(CareRequest.id == request_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row is None:
        return False
    if row.status not in _OVER:
        raise StillInUseError("close the request before erasing it")
    forget_phone(session, row.requester.phone)
    erase_request(session, request_id)
    audit(session, actor, "privacy.request_erased", "care_request", str(request_id), request)
    session.commit()
    return True


def erase_caregiver_now(
    session: Session, caregiver_id: uuid.UUID, actor: User, request: Request | None = None
) -> bool:
    if not erase_caregiver(session, caregiver_id):
        return False
    audit(session, actor, "privacy.caregiver_erased", "caregiver", str(caregiver_id), request)
    session.commit()
    return True

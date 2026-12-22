"""A request stops before a placement: the family gives up, or the operator closes it."""

import uuid

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import request_ip
from app.families.follow_up import RequestConflictError
from app.models import AuditLog, CareRequest, User
from app.models.enums import CloseReason, RequestStatus

# Nothing was proposed yet: cancelled. Afterwards: closed (docs/diagrams/states.md).
FAMILY_TRANSITIONS = {
    RequestStatus.SUBMITTED: RequestStatus.CANCELLED,
    RequestStatus.IN_REVIEW: RequestStatus.CANCELLED,
}
STAFF_TRANSITIONS = FAMILY_TRANSITIONS | {
    RequestStatus.PROPOSED: RequestStatus.CLOSED,
    RequestStatus.OUTCOME_SENT: RequestStatus.CLOSED,
}


def close_request(
    session: Session,
    request_id: uuid.UUID,
    reason: CloseReason,
    actor: User | None,
    request: Request | None = None,
) -> CareRequest:
    """Cancel or close the request. `actor=None` is the family, which can only cancel."""
    care_request = session.scalar(
        select(CareRequest)
        .where(CareRequest.id == request_id)
        .with_for_update()
        # The family session has already loaded the row, before the lock.
        .execution_options(populate_existing=True)
    )
    if care_request is None:
        raise LookupError(f"care request {request_id} not found")
    previous = care_request.status
    target = (STAFF_TRANSITIONS if actor else FAMILY_TRANSITIONS).get(previous)
    if target is None:
        raise RequestConflictError(f"cannot close a request in status {previous.value}")
    care_request.status = target
    session.add(
        AuditLog(
            actor_user_id=actor.id if actor else None,
            actor_kind="user" if actor else "family",
            action=f"request.{target.value}",
            entity_type="care_request",
            entity_id=str(request_id),
            ip=request_ip(request),
            details={
                "reason": reason.value,
                "from_status": previous.value,
                "to_status": target.value,
            },
        )
    )
    session.commit()
    return care_request

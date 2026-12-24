"""People who left only a first name and a phone to be called back (#59).

Nothing about the person who needs care is kept here. A row lives until the first of these: an
operator has called, the same phone sends the full form, or `RETENTION` has passed.
"""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import Request
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.audit import audit, request_ip
from app.models import AuditLog, CallbackRequest, PhoneDraft, User
from app.schemas.requests import CallbackIn, CallbackOut

RETENTION = timedelta(days=30)
_MAX_LISTED = 200


class CallbackNotFoundError(Exception):
    """Already called by a colleague, replaced by a full request, or expired."""


def canonical_phone(phone: str) -> str:
    """One spelling for each number: no spaces, Italian prefix when none is given."""
    digits = phone.replace(" ", "")
    if digits.startswith("+"):
        return digits
    if digits.startswith("0039"):
        return f"+{digits[2:]}"
    return f"+39{digits}"


def forget_expired(session: Session) -> int:
    """Called every night and whenever the list is used: nobody sees an expired row."""
    limit = datetime.now(UTC) - RETENTION
    gone = session.scalars(
        delete(CallbackRequest)
        .where(CallbackRequest.created_at < limit)
        .returning(CallbackRequest.id)
    ).all()
    return len(gone)


def forget_phone(session: Session, phone: str | None) -> None:
    """The full form arrived: the operator calls about that. The caller commits."""
    if phone:
        for table in (CallbackRequest, PhoneDraft):
            session.execute(delete(table).where(table.phone == canonical_phone(phone)))


def leave_phone(session: Session, body: CallbackIn, request: Request) -> None:
    """Asking twice keeps the first row, and its place in the list."""
    forget_expired(session)
    created = session.scalar(
        insert(CallbackRequest)
        .values(id=uuid.uuid4(), first_name=body.first_name, phone=canonical_phone(body.phone))
        .on_conflict_do_nothing(index_elements=[CallbackRequest.phone])
        .returning(CallbackRequest.id)
    )
    if created is not None:
        session.add(
            AuditLog(
                actor_kind="family",
                action="callback.requested",
                entity_type="callback_request",
                entity_id=str(created),
                ip=request_ip(request),
            )
        )
    session.commit()


def list_callbacks(session: Session, user: User, request: Request) -> list[CallbackOut]:
    """Who waits for a call, oldest first."""
    forget_expired(session)
    rows = session.scalars(
        select(CallbackRequest)
        .order_by(CallbackRequest.created_at, CallbackRequest.id)
        .limit(_MAX_LISTED)
    )
    result = [CallbackOut.model_validate(row) for row in rows]
    if result:
        ids = [str(item.id) for item in result]
        audit(session, user, "callback.listed", "callback_request", None, request, ids=ids)
    session.commit()
    return result


def close_callback(session: Session, callback_id: uuid.UUID, user: User, request: Request) -> None:
    """The call was made: name and phone are deleted at once."""
    deleted = session.scalar(
        delete(CallbackRequest)
        .where(CallbackRequest.id == callback_id)
        .returning(CallbackRequest.id)
    )
    if deleted is None:
        raise CallbackNotFoundError("callback not found")
    audit(session, user, "callback.done", "callback_request", str(callback_id), request)
    session.commit()

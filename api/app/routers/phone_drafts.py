"""Operators: calls answered by the voice assistant, to check with the person (#112)."""

import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.db import get_session
from app.families.service import FamilyRequestValidationError, send_magic_link_email
from app.phone import drafts
from app.routers import PENDING
from app.schemas.phone import PhoneDraftOut, PhoneDraftSummary
from app.schemas.requests import CareRequestCreated, CareRequestIn
from app.security import StaffUser

log = logging.getLogger(__name__)

router = APIRouter(prefix="/phone-drafts", tags=["requests"], responses=PENDING)
DbSession = Annotated[Session, Depends(get_session)]


def _gone(exc: drafts.DraftNotFoundError) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, str(exc))


@router.get("")
def list_phone_drafts(
    request: Request, response: Response, user: StaffUser, session: DbSession
) -> list[PhoneDraftSummary]:
    """Names and phones to call, oldest first. Writes an audit entry."""
    response.headers["Cache-Control"] = "no-store"
    return drafts.list_drafts(session, user, request)


@router.get("/{draft_id}")
def get_phone_draft(
    draft_id: uuid.UUID, request: Request, response: Response, user: StaffUser, session: DbSession
) -> PhoneDraftOut:
    """The confirmed answers. Writes an audit entry."""
    response.headers["Cache-Control"] = "no-store"
    try:
        return drafts.view_draft(session, draft_id, user, request)
    except drafts.DraftNotFoundError as exc:
        raise _gone(exc) from exc


@router.delete("/{draft_id}", status_code=204)
def discard_phone_draft(
    draft_id: uuid.UUID, request: Request, user: StaffUser, session: DbSession
) -> None:
    """The person does not need it any more: everything the call left is deleted."""
    try:
        drafts.discard_draft(session, draft_id, user, request)
    except drafts.DraftNotFoundError as exc:
        raise _gone(exc) from exc


@router.post("/{draft_id}/request", status_code=201)
def complete_phone_draft(
    draft_id: uuid.UUID,
    body: CareRequestIn,
    request: Request,
    user: StaffUser,
    session: DbSession,
) -> CareRequestCreated:
    """The operator read the answers back to the person and completed them. The draft is deleted."""
    try:
        created = drafts.request_from_draft(session, draft_id, body, user, request)
    except drafts.DraftNotFoundError as exc:
        raise _gone(exc) from exc
    except FamilyRequestValidationError as exc:
        session.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    message = "Richiesta creata. La famiglia riceve il link personale via email."
    try:
        send_magic_link_email(created.requester.email, created.id)
    except Exception:
        log.exception("Could not send family magic-link email for request %s", created.id)
        message = "Richiesta creata, ma l'email con il link personale non è partita."
    return CareRequestCreated(id=created.id, status=created.status, message_it=message)

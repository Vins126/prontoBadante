"""Operators: people who asked to be called back (#59)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.db import get_session
from app.families import callbacks
from app.routers import PENDING
from app.schemas.requests import CallbackOut
from app.security import StaffUser

router = APIRouter(prefix="/callbacks", tags=["requests"], responses=PENDING)
DbSession = Annotated[Session, Depends(get_session)]


@router.get("")
def list_callbacks(
    request: Request, response: Response, user: StaffUser, session: DbSession
) -> list[CallbackOut]:
    """First names and phones to call, oldest first. Writes an audit entry."""
    response.headers["Cache-Control"] = "no-store"
    return callbacks.list_callbacks(session, user, request)


@router.delete("/{callback_id}", status_code=204)
def close_callback(
    callback_id: uuid.UUID, request: Request, user: StaffUser, session: DbSession
) -> None:
    """The person was called: deletes name and phone."""
    try:
        callbacks.close_callback(session, callback_id, user, request)
    except callbacks.CallbackNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Callback not found") from exc

"""Operators: what to do today (#101)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.db import get_session
from app.routers import PENDING
from app.schemas.todo import TodoOut
from app.security import StaffUser
from app.todo import list_todo

router = APIRouter(prefix="/todo", tags=["requests"], responses=PENDING)


@router.get("")
def get_todo(
    request: Request,
    response: Response,
    user: StaffUser,
    session: Annotated[Session, Depends(get_session)],
) -> TodoOut:
    """30-day checks, families that did not answer, qualifications about to expire. Audited."""
    response.headers["Cache-Control"] = "no-store"
    return list_todo(session, user, request)

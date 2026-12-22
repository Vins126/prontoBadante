"""Public: a caregiver answers a proposal from the link in her email (#85).

The token travels in the body, never in an API URL, and is never echoed back.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.db import get_session
from app.families.rate_limit import SlidingWindowRateLimiter
from app.families.tokens import InvalidFamilyTokenError
from app.matching.caregiver_ask import answer_ask, view_ask
from app.matching.outcome_errors import MatchTransitionConflictError
from app.routers import PENDING
from app.routers.family import FamilyRoute
from app.schemas.matching import CaregiverAskAnswerIn, CaregiverAskIn, CaregiverAskOut

rate_limiter = SlidingWindowRateLimiter(limit=60, window_seconds=3600)


def rate_limit(request: Request) -> None:
    key = request.client.host if request.client is not None else "unknown"
    if not rate_limiter.allow(key):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many requests, please try again later",
            headers={"Retry-After": str(rate_limiter.retry_after_seconds(key))},
        )


router = APIRouter(
    prefix="/proposal",
    tags=["proposal"],
    responses=PENDING,
    route_class=FamilyRoute,
    dependencies=[Depends(rate_limit)],
)
DbSession = Annotated[Session, Depends(get_session)]


@router.post("/view")
def view(body: CaregiverAskIn, response: Response, session: DbSession) -> CaregiverAskOut:
    """Opening the link answers nothing: mail scanners open links too."""
    response.headers["Cache-Control"] = "no-store"
    try:
        return view_ask(session, body.token)
    except InvalidFamilyTokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired link") from None
    except MatchTransitionConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc


@router.post("/answer", status_code=204)
def answer(body: CaregiverAskAnswerIn, request: Request, session: DbSession) -> None:
    """One answer per link."""
    try:
        answer_ask(session, body.token, body.available, request)
    except InvalidFamilyTokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired link") from None
    except MatchTransitionConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc

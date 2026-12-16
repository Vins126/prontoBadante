"""Lane C: the family form, magic link session, OTP and status page."""

import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.db import get_session
from app.families.rate_limit import SlidingWindowRateLimiter
from app.families.service import (
    FamilyRequestValidationError,
    create_family_request,
    latest_open_request_for_email,
    send_magic_link_email,
)
from app.routers import PENDING, pending
from app.schemas.requests import (
    CareRequestCreated,
    CareRequestIn,
    FamilyRequestView,
    FamilySessionIn,
    MagicLinkIn,
    OtpVerifyIn,
)
from app.security import FamilyRequest

log = logging.getLogger(__name__)

router = APIRouter(prefix="/family", tags=["family"], responses=PENDING)
rate_limiter = SlidingWindowRateLimiter(limit=10, window_seconds=3600)


def _client_ip(request: Request) -> str:
    return request.client.host if request.client is not None else "unknown"


def _rate_limit(request: Request, endpoint: str) -> None:
    key = f"{endpoint}:{_client_ip(request)}"
    if not rate_limiter.allow(key):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many requests, please try again later",
            headers={"Retry-After": str(rate_limiter.retry_after_seconds(key))},
        )


def rate_limit_family_requests(request: Request) -> None:
    _rate_limit(request, "family-requests")


def rate_limit_magic_link(request: Request) -> None:
    _rate_limit(request, "family-magic-link")


@router.post(
    "/requests",
    status_code=201,
    dependencies=[Depends(rate_limit_family_requests)],
)
def submit_request(
    body: CareRequestIn,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
) -> CareRequestCreated:
    """Public: saves the form and emails a personal signed link (no password)."""
    try:
        care_request = create_family_request(
            session,
            body,
            client_ip=_client_ip(request),
        )
    except FamilyRequestValidationError as exc:
        session.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc

    try:
        send_magic_link_email(care_request.requester.email, care_request.id)
    except Exception:
        # The request is safely stored; the family can ask for a new link instead
        # of resubmitting the whole form and creating a duplicate request.
        log.exception("Could not send family magic-link email for request %s", care_request.id)
        return CareRequestCreated(
            id=care_request.id,
            status=care_request.status,
            message_it=(
                "Richiesta ricevuta. Se non ricevi il link via email, "
                "richiedilo di nuovo dalla pagina di stato."
            ),
        )
    return CareRequestCreated(id=care_request.id, status=care_request.status)


@router.post(
    "/magic-link",
    status_code=202,
    dependencies=[Depends(rate_limit_magic_link)],
)
def resend_magic_link(
    body: MagicLinkIn,
    background: BackgroundTasks,
    session: Annotated[Session, Depends(get_session)],
) -> None:
    """Always 202, whether or not the email exists (no user enumeration)."""
    care_request = latest_open_request_for_email(session, str(body.email))
    if care_request is not None:
        # After the response: waiting for SMTP here would reveal, by timing, that the email
        # has an open request.
        background.add_task(_resend_email, care_request.requester.email, care_request.id)


def _resend_email(email: str, request_id: uuid.UUID) -> None:
    try:
        send_magic_link_email(email, request_id)
    except Exception:
        log.exception("Could not resend family magic-link email for request %s", request_id)


@router.post("/session", status_code=204)
def open_session(body: FamilySessionIn, response: Response) -> None:
    """Exchanges the magic-link token for a short-lived session cookie."""
    pending("C2-family-session-otp.md")


@router.get("/request")
def my_request(req: FamilyRequest) -> FamilyRequestView:
    pending("C2-family-session-otp.md")


@router.post("/otp", status_code=202)
def send_otp(req: FamilyRequest) -> None:
    """Sends an OTP (simulated SMS in the MVP) before showing sensitive data."""
    pending("C2-family-session-otp.md")


@router.post("/otp/verify", status_code=204)
def verify_otp(req: FamilyRequest, body: OtpVerifyIn) -> None:
    pending("C2-family-session-otp.md")

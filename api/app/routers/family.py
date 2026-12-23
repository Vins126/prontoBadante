"""Lane C: the family form, magic link session, OTP and status page."""

import logging
import uuid
from collections.abc import Callable, Coroutine
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from sqlalchemy.orm import Session

from app.config import get_settings
from app.costs import estimate_for
from app.db import get_session
from app.families import otp as family_otp
from app.families.callbacks import leave_phone
from app.families.closing import close_request
from app.families.follow_up import RequestConflictError
from app.families.otp import InvalidOtpError, OtpRateLimitError, OtpSender, get_otp_sender
from app.families.rate_limit import SlidingWindowRateLimiter
from app.families.service import (
    FamilyRequestValidationError,
    create_family_request,
    family_request_view,
    latest_open_request_for_email,
    send_magic_link_email,
)
from app.families.tokens import (
    FAMILY_COOKIE,
    OTP_SESSION_LIFETIME,
    SESSION_LIFETIME,
    FamilySessionClaims,
    InvalidFamilyTokenError,
    issue_family_session,
    verify_family_session_token,
    verify_family_token,
)
from app.matching.family_answer import answer_proposal, view_proposal
from app.matching.outcome_errors import MatchNotFoundError, MatchTransitionConflictError
from app.models import CareRequest
from app.routers import PENDING
from app.schemas.requests import (
    CallbackIn,
    CareRequestCreated,
    CareRequestIn,
    FamilyAnswerIn,
    FamilyCancelIn,
    FamilyProposalOut,
    FamilyRequestView,
    FamilySessionIn,
    MagicLinkIn,
    OtpVerifyIn,
)
from app.security import FamilyRequest

log = logging.getLogger(__name__)

# Fields whose submitted value must never be echoed back in a validation
# error: the magic-link token and the OTP code are secrets, the email is
# personal data. The form fields are already sanitised by FormInput.
_SENSITIVE_FIELDS = {"token", "code", "email"}


class FamilyRoute(APIRoute):
    """Keep tokens, codes and emails out of validation errors."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                return await handler(request)
            except RequestValidationError as exc:
                errors = []
                for error in exc.errors():
                    loc = error.get("loc", ["body"])
                    sensitive = bool(loc) and loc[-1] in _SENSITIVE_FIELDS
                    item: dict[str, Any] = {
                        "loc": loc,
                        "msg": "invalid value" if sensitive else error.get("msg", "invalid value"),
                        "type": error.get("type", "value_error"),
                        "input": None,
                    }
                    # Only numeric limits stay: text in ctx can quote input.
                    ctx = {
                        key: value
                        for key, value in (error.get("ctx") or {}).items()
                        if isinstance(value, int | float)
                    }
                    if ctx:
                        item["ctx"] = ctx
                    errors.append(item)
                raise RequestValidationError(errors) from None

        return handle


router = APIRouter(prefix="/family", tags=["family"], responses=PENDING, route_class=FamilyRoute)
rate_limiter = SlidingWindowRateLimiter(limit=10, window_seconds=3600)
DbSession = Annotated[Session, Depends(get_session)]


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


def rate_limit_callbacks(request: Request) -> None:
    _rate_limit(request, "family-callbacks")


def rate_limit_magic_link(request: Request) -> None:
    _rate_limit(request, "family-magic-link")


@router.post("/callbacks", status_code=204, dependencies=[Depends(rate_limit_callbacks)])
def ask_callback(body: CallbackIn, request: Request, session: DbSession) -> None:
    """Public: first name and phone only, for who prefers a call to the form."""
    leave_phone(session, body, request)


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


def _set_family_cookie(response: Response, token: str, max_age_seconds: int) -> None:
    response.set_cookie(
        FAMILY_COOKIE,
        token,
        max_age=max(1, max_age_seconds),
        httponly=True,
        secure=get_settings().secure_cookies,
        samesite="lax",
        path="/",
    )
    response.headers["Cache-Control"] = "no-store"


def _session_claims(request: Request, care_request: CareRequest) -> FamilySessionClaims:
    """Claims verified by ``current_family_request`` for this request."""
    claims = getattr(request.state, "family_session", None)
    if isinstance(claims, FamilySessionClaims) and claims.request_id == care_request.id:
        return claims
    # Dependency overridden (tests, other lanes): verify the cookie here.
    token = request.cookies.get(FAMILY_COOKIE)
    try:
        claims = verify_family_session_token(token or "")
    except InvalidFamilyTokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated") from None
    if claims.request_id != care_request.id:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    return claims


@router.post("/session", status_code=204)
def open_session(body: FamilySessionIn, response: Response, session: DbSession) -> None:
    """Exchanges the magic-link token for a session cookie."""
    # The token stays reusable until it expires (an elderly user may click
    # the link twice); each exchange opens a fresh session bound to that
    # one care request.
    try:
        request_id = verify_family_token(body.token)
    except InvalidFamilyTokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired magic link") from None
    if session.get(CareRequest, request_id) is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired magic link")
    token, _claims = issue_family_session(request_id)
    _set_family_cookie(response, token, int(SESSION_LIFETIME.total_seconds()))


@router.get("/request")
def my_request(req: FamilyRequest, response: Response) -> FamilyRequestView:
    response.headers["Cache-Control"] = "no-store"
    return family_request_view(req)


@router.post("/request/cancel")
def cancel_my_request(
    req: FamilyRequest,
    body: FamilyCancelIn,
    request: Request,
    response: Response,
    session: DbSession,
) -> FamilyRequestView:
    """The family gives up or withdraws the consent, before the search starts."""
    try:
        cancelled = close_request(session, req.id, body.reason, None, request)
    except RequestConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    response.headers["Cache-Control"] = "no-store"
    return family_request_view(cancelled)


def _require_code(request: Request, care_request: CareRequest) -> None:
    if not _session_claims(request, care_request).otp_verified:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "One-time code required")


@router.get("/request/proposal")
def my_proposal(
    req: FamilyRequest, request: Request, response: Response, session: DbSession
) -> FamilyProposalOut:
    """The caregiver proposed by the operator. Needs the one-time code (403 without)."""
    _require_code(request, req)
    response.headers["Cache-Control"] = "no-store"
    try:
        proposal = view_proposal(session, req.id)
    except MatchNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No open proposal") from exc
    proposal.cost = estimate_for(req)
    return proposal


@router.post("/request/proposal/answer")
def answer_my_proposal(
    req: FamilyRequest,
    body: FamilyAnswerIn,
    request: Request,
    response: Response,
    session: DbSession,
) -> FamilyRequestView:
    """A yes waits for the operator's confirmation; a no goes back to the choice at once."""
    _require_code(request, req)
    response.headers["Cache-Control"] = "no-store"
    try:
        answered = answer_proposal(session, req.id, body.answer, request)
    except (MatchNotFoundError, MatchTransitionConflictError) as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "the proposal is no longer open") from exc
    return family_request_view(answered)


@router.post("/otp", status_code=202)
def send_otp(
    req: FamilyRequest,
    request: Request,
    response: Response,
    background: BackgroundTasks,
    session: DbSession,
    sender: Annotated[OtpSender, Depends(get_otp_sender)],
) -> None:
    """Sends an OTP (simulated SMS in the MVP) before showing sensitive data."""
    claims = _session_claims(request, req)
    # Read the recipient now, while the DB session is open; delivery runs
    # after the response so a slow or broken SMTP server cannot fail the 202.
    email = req.requester.email
    phone = req.requester.phone
    try:
        code = family_otp.issue_otp(session, req, claims, client_ip=_client_ip(request))
    except OtpRateLimitError as exc:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many requests, please try again later",
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc
    except InvalidOtpError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated") from None
    background.add_task(family_otp.deliver_otp, sender, req.id, email, phone, code)
    response.headers["Cache-Control"] = "no-store"


@router.post("/otp/verify", status_code=204)
def verify_otp(
    req: FamilyRequest,
    body: OtpVerifyIn,
    request: Request,
    response: Response,
    session: DbSession,
) -> None:
    # Data beyond the status will require the OTP-verified flag; the MVP
    # contract does not expose such data yet, so for now the flag is only
    # set on the re-issued cookie, which lasts two hours at most.
    claims = _session_claims(request, req)
    try:
        family_otp.verify_otp(session, req, claims, body.code, client_ip=_client_ip(request))
    except InvalidOtpError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired OTP code") from None
    token, renewed = issue_family_session(
        req.id,
        session_id=claims.session_id,
        otp_verified=True,
        issued_at=claims.issued_at,
        expires_at=min(claims.expires_at, datetime.now(UTC) + OTP_SESSION_LIFETIME),
    )
    remaining = int((renewed.expires_at - datetime.now(UTC)).total_seconds())
    _set_family_cookie(response, token, remaining)

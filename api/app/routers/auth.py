"""Lane A: staff and caregiver login, TOTP 2FA, session cookie."""

from collections.abc import Callable, Coroutine
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from sqlalchemy.orm import Session

from app.audit import request_ip
from app.auth import password_reset, totp
from app.auth.passwords import authenticate, requires_totp
from app.auth.tokens import (
    COOKIE,
    device_cookie,
    is_trusted_device,
    issue_token,
    session_identity,
    set_device_cookie,
    set_session_cookie,
)
from app.config import get_settings
from app.db import get_session
from app.models import AuditLog, User
from app.routers import PENDING
from app.schemas.auth import (
    LoginIn,
    LoginOut,
    MeOut,
    NewPasswordIn,
    PasswordResetIn,
    TotpSetupOut,
    TotpVerifyIn,
)
from app.security import current_user


class AuthRoute(APIRoute):
    """Keep passwords, challenge tokens and codes out of validation errors."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                return await handler(request)
            except RequestValidationError as exc:
                # Keep where and why (the web shows it per field), drop the submitted values.
                raise RequestValidationError(
                    [
                        {
                            "loc": error.get("loc", ["body"]),
                            "msg": "invalid login data",
                            "type": error.get("type", "value_error"),
                            "input": None,
                        }
                        for error in exc.errors()
                    ]
                ) from None

        return handle


router = APIRouter(prefix="/auth", tags=["auth"], responses=PENDING, route_class=AuthRoute)
DbSession = Annotated[Session, Depends(get_session)]


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, session: DbSession) -> LoginOut:
    """Password check (argon2). Staff get a TOTP challenge; caregivers get the session cookie.

    Staff on a browser remembered at the last code get the session cookie too.
    """
    # Leave forwarded headers to the ASGI server's trusted proxy configuration.
    host = request.client.host if request.client else None
    user, version = authenticate(session, body.email, body.password, host)
    trusted = is_trusted_device(user, request.cookies.get(device_cookie(user)))
    if requires_totp(user) and not trusted:
        if not user.totp_enabled:
            user.totp_secret_encrypted = None
            set_session_cookie(response, user, version, pending=True)
        response.headers["Cache-Control"] = "no-store"
        challenge = issue_token(user, version, "challenge")
        session.commit()
        return LoginOut(requires_totp=True, challenge_token=challenge)

    if trusted:
        event = session.get_one(AuditLog, version)
        event.details = {"outcome": "trusted_device"}
    user.last_login_at = datetime.now(UTC)
    set_session_cookie(response, user, version)
    session.commit()
    return LoginOut(requires_totp=False)


@router.post("/totp/verify", status_code=204)
def verify_totp(
    body: TotpVerifyIn, request: Request, response: Response, session: DbSession
) -> None:
    """Second factor for staff; sets the session cookie."""
    host = request.client.host if request.client else None
    user, version = totp.verify(session, body.challenge_token, body.code, host)
    set_session_cookie(response, user, version)
    if body.remember_device:
        set_device_cookie(response, user)
        session.add(
            AuditLog(
                actor_user_id=user.id,
                actor_kind="user",
                action="auth.device_remembered",
                entity_type="user",
                entity_id=str(user.id),
                ip=request_ip(request),
            )
        )
    session.commit()


@router.post("/totp/setup")
def setup_totp(request: Request, response: Response, session: DbSession) -> TotpSetupOut:
    uri = totp.setup(session, request.cookies.get(COOKIE))
    response.headers["Cache-Control"] = "no-store"
    session.commit()
    return TotpSetupOut(otpauth_uri=uri)


@router.post("/password-reset", status_code=202)
def request_password_reset(
    body: PasswordResetIn, request: Request, background: BackgroundTasks, session: DbSession
) -> None:
    """Sends a link, valid for 30 minutes. Same answer whether or not the address has an account."""
    host = request.client.host if request.client else None
    password_reset.allow_request(session, body.email, host)
    background.add_task(password_reset.send_link, body.email)


@router.post("/password-reset/confirm", status_code=204)
def confirm_password_reset(
    body: NewPasswordIn, request: Request, background: BackgroundTasks, session: DbSession
) -> None:
    """Ends every open session. It does not sign in: staff still need the second factor."""
    host = request.client.host if request.client else None
    email = password_reset.set_password(session, body.token, body.password, host)
    session.commit()
    background.add_task(password_reset.send_changed_notice, email)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, session: DbSession) -> None:
    identity = session_identity(session, request.cookies.get(COOKIE))
    if identity:
        user, version = identity
        session.add(
            AuditLog(
                actor_user_id=user.id,
                actor_kind="user",
                action="auth.logout",
                entity_type="session",
                entity_id=str(version),
                ip=request_ip(request),
            )
        )
        session.commit()
    response.delete_cookie(
        COOKIE, secure=get_settings().secure_cookies, httponly=True, samesite="lax"
    )


@router.get("/me")
def me(user: Annotated[User, Depends(current_user)]) -> MeOut:
    return MeOut.model_validate(user)

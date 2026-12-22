"""Lane A: staff and caregiver login, TOTP 2FA, session cookie."""

from collections.abc import Callable, Coroutine
from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from sqlalchemy.orm import Session

from app.audit import audit, request_ip
from app.auth import devices, password_reset, totp
from app.auth.passwords import authenticate, requires_totp
from app.auth.tokens import (
    COOKIE,
    issue_token,
    session_identity,
    set_session_cookie,
)
from app.config import get_settings
from app.db import get_session
from app.models import AuditLog, User
from app.routers import PENDING
from app.schemas.auth import (
    DeviceOut,
    EmailNotices,
    LoginIn,
    LoginOut,
    MeOut,
    NewPasswordIn,
    PasswordResetIn,
    TotpSetupOut,
    TotpVerifyIn,
)
from app.security import StaffUser, current_user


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
    device = devices.find(session, user, request.cookies.get(devices.cookie_name(user)))
    if requires_totp(user) and device is None:
        if not user.totp_enabled:
            user.totp_secret_encrypted = None
            set_session_cookie(response, user, version, pending=True)
        response.headers["Cache-Control"] = "no-store"
        challenge = issue_token(user, version, "challenge")
        session.commit()
        return LoginOut(requires_totp=True, challenge_token=challenge)

    if device is not None:
        device.last_used_at = datetime.now(UTC)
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
        old = request.cookies.get(devices.cookie_name(user))
        devices.remember(session, response, user, request.headers.get("user-agent"), old)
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


@router.get("/email-notices")
def get_email_notices(user: StaffUser) -> EmailNotices:
    return EmailNotices(enabled=user.email_notices)


@router.put("/email-notices")
def set_email_notices(body: EmailNotices, user: StaffUser, session: DbSession) -> EmailNotices:
    """Each account decides for itself. Emails about its password are always sent."""
    session.get_one(User, user.id).email_notices = body.enabled
    session.commit()
    return body


@router.get("/devices")
def list_devices(user: StaffUser, session: DbSession, request: Request) -> list[DeviceOut]:
    """The own browsers that skip the second factor."""
    current = devices.find(session, user, request.cookies.get(devices.cookie_name(user)))
    return [
        DeviceOut(
            id=device.id,
            label=device.label,
            created_at=device.created_at,
            last_used_at=device.last_used_at,
            expires_at=device.expires_at,
            current=current is not None and device.id == current.id,
        )
        for device in devices.of_user(session, user.id)
    ]


@router.delete("/devices", status_code=204)
def forget_devices(user: StaffUser, session: DbSession, request: Request) -> None:
    count = devices.forget(session, user.id)
    if count:
        audit(session, user, "auth.devices_forgotten", "user", str(user.id), request, count=count)
        session.commit()


@router.delete("/devices/{device_id}", status_code=204)
def forget_device(device_id: UUID, user: StaffUser, session: DbSession, request: Request) -> None:
    """That browser is asked for the code at its next login. An open session goes on."""
    if not devices.forget(session, user.id, device_id):
        raise HTTPException(404, "Device not found")
    audit(session, user, "auth.devices_forgotten", "user", str(user.id), request, count=1)
    session.commit()

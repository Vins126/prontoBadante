"""Lane A: staff and caregiver login, TOTP 2FA, session cookie."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.auth.passwords import authenticate, requires_totp
from app.auth.tokens import COOKIE, issue_token, set_session_cookie, verify_token
from app.db import get_session
from app.models import AuditLog, User
from app.routers import PENDING, pending
from app.schemas.auth import LoginIn, LoginOut, MeOut, TotpSetupOut, TotpVerifyIn
from app.security import StaffUser, current_user

router = APIRouter(prefix="/auth", tags=["auth"], responses=PENDING)
DbSession = Annotated[Session, Depends(get_session)]


@router.post("/login")
def login(body: LoginIn, response: Response, session: DbSession) -> LoginOut:
    """Password check (argon2). Staff get a TOTP challenge; caregivers get the session cookie."""
    user, version = authenticate(session, body.email, body.password)
    if requires_totp(user):
        challenge = issue_token(user, version, "challenge")
        session.commit()
        return LoginOut(requires_totp=True, challenge_token=challenge)

    user.last_login_at = datetime.now(UTC)
    set_session_cookie(response, user, version)
    session.commit()
    return LoginOut(requires_totp=False)


@router.post("/totp/verify", status_code=204)
def verify_totp(body: TotpVerifyIn, response: Response) -> None:
    """Second factor for staff; sets the session cookie."""
    pending("A2-totp-2fa.md")


@router.post("/totp/setup")
def setup_totp(user: StaffUser) -> TotpSetupOut:
    pending("A2-totp-2fa.md")


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, session: DbSession) -> None:
    identity = verify_token(session, request.cookies.get(COOKIE), "session")
    if identity:
        user, version = identity
        session.add(
            AuditLog(
                actor_user_id=user.id,
                actor_kind="user",
                action="auth.logout",
                entity_type="session",
                entity_id=str(version),
            )
        )
        session.commit()
    response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="lax")


@router.get("/me")
def me(user: Annotated[User, Depends(current_user)]) -> MeOut:
    return MeOut.model_validate(user)

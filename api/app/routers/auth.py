"""Lane A: staff and caregiver login, TOTP 2FA, session cookie."""

from fastapi import APIRouter, Response

from app.routers import PENDING, pending
from app.schemas.auth import LoginIn, LoginOut, MeOut, TotpSetupOut, TotpVerifyIn
from app.security import StaffUser

router = APIRouter(prefix="/auth", tags=["auth"], responses=PENDING)


@router.post("/login")
def login(body: LoginIn, response: Response) -> LoginOut:
    """Password check (argon2). Staff get a TOTP challenge; caregivers get the session cookie."""
    pending("A1-auth-login.md")


@router.post("/totp/verify", status_code=204)
def verify_totp(body: TotpVerifyIn, response: Response) -> None:
    """Second factor for staff; sets the session cookie."""
    pending("A2-totp-2fa.md")


@router.post("/totp/setup")
def setup_totp(user: StaffUser) -> TotpSetupOut:
    pending("A2-totp-2fa.md")


@router.post("/logout", status_code=204)
def logout(response: Response) -> None:
    pending("A1-auth-login.md")


@router.get("/me")
def me() -> MeOut:
    pending("A1-auth-login.md")

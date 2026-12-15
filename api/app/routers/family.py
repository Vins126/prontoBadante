"""Lane C: the family form, magic link session, OTP and status page."""

from fastapi import APIRouter, Response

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

router = APIRouter(prefix="/family", tags=["family"], responses=PENDING)


@router.post("/requests", status_code=201)
def submit_request(body: CareRequestIn) -> CareRequestCreated:
    """Public: saves the form and emails a personal signed link (no password)."""
    pending("C1-family-request-api.md")


@router.post("/magic-link", status_code=202)
def resend_magic_link(body: MagicLinkIn) -> None:
    """Always 202, whether or not the email exists (no user enumeration)."""
    pending("C1-family-request-api.md")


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

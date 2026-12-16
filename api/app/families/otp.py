"""One-time codes for the family session (spec C2).

There is no OTP table in the shared contract, so the hashed code and its
attempts live in ``audit_logs`` rows, the same pattern the staff TOTP
challenge uses. The code itself is never stored or logged: only an
HMAC-SHA256 of it, keyed with ``SECRET_KEY`` and bound to the care request
and the session that asked for it. Verifying locks the care-request row, so
concurrent attempts cannot slip past the five-attempt limit or both succeed
with the same code.
"""

import hashlib
import hmac
import ipaddress
import logging
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Protocol

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app import mail
from app.config import get_settings
from app.families.tokens import FamilySessionClaims
from app.models import AuditLog, CareRequest

log = logging.getLogger(__name__)

OTP_LIFETIME = timedelta(minutes=10)
MAX_ATTEMPTS = 5
# A locked code can be replaced right away, but not endlessly: each new code
# is five more guesses, so cap how many codes one request gets per hour.
MAX_SENDS_PER_HOUR = 10
_SEND_WINDOW = timedelta(hours=1)

_SENT = "family.otp_sent"
_FAILED = "family.otp_failed"
_VERIFIED = "family.otp_verified"


class InvalidOtpError(ValueError):
    """The code is wrong, expired, locked, already used or was never sent."""


class OtpRateLimitError(ValueError):
    """Too many codes requested for this care request in the last hour."""

    def __init__(self, retry_after_seconds: int) -> None:
        super().__init__("Too many OTP requests")
        self.retry_after_seconds = max(1, retry_after_seconds)


class OtpSender(Protocol):
    """Delivery channel for the code. A real SMS provider plugs in here."""

    def send(
        self,
        *,
        care_request_id: uuid.UUID,
        email: str,
        phone: str | None,
        code: str,
    ) -> None: ...


class SimulatedSmsOtpSender:
    """MVP delivery: the "SMS" is an email (Mailpit in development).

    The log line deliberately carries neither the code nor the recipient:
    the email is the delivery channel, the log only proves a send happened.
    """

    def send(
        self,
        *,
        care_request_id: uuid.UUID,
        email: str,
        phone: str | None,
        code: str,
    ) -> None:
        body = (
            "Ciao,\n\n"
            "il tuo codice di verifica prontoBadante è:\n\n"
            f"{code}\n\n"
            "Il codice è valido per 10 minuti. "
            "Non condividerlo con altre persone.\n\n"
            "Se non hai chiesto tu questo codice, ignora questa email.\n"
        )
        mail.send_email(email, "Il tuo codice di verifica prontoBadante", body)
        log.info("Simulated SMS OTP sent by email for care request %s", care_request_id)


def get_otp_sender() -> OtpSender:
    return SimulatedSmsOtpSender()


def deliver_otp(
    sender: OtpSender,
    care_request_id: uuid.UUID,
    email: str,
    phone: str | None,
    code: str,
) -> None:
    """Background delivery: a broken SMTP server must not fail the 202."""
    try:
        sender.send(care_request_id=care_request_id, email=email, phone=phone, code=code)
    except Exception:
        log.exception("Could not send family OTP for care request %s", care_request_id)


def _generate_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def _code_hash(request_id: uuid.UUID, session_id: str, code: str) -> str:
    key = get_settings().secret_key.get_secret_value().encode("utf-8")
    message = f"family-otp:v1:{request_id}:{session_id}:{code}".encode()
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def _audit_ip(client_ip: str | None) -> str | None:
    if client_ip is None:
        return None
    try:
        return str(ipaddress.ip_address(client_ip))
    except ValueError:
        return None


def _lock_request(session: Session, request_id: uuid.UUID) -> CareRequest | None:
    statement = (
        select(CareRequest)
        .where(CareRequest.id == request_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return session.scalars(statement).first()


def _sent_events(request_id: uuid.UUID) -> Select[AuditLog]:
    return select(AuditLog).where(
        AuditLog.action == _SENT,
        AuditLog.entity_type == "care_request",
        AuditLog.entity_id == str(request_id),
    )


def issue_otp(
    session: Session,
    care_request: CareRequest,
    claims: FamilySessionClaims,
    *,
    client_ip: str | None,
    now: datetime | None = None,
) -> str:
    """Store a fresh hashed code for this session and return it for delivery.

    A new code supersedes the previous one for the same session. The caller
    delivers the returned code; it is not stored anywhere in plain text.
    """
    if claims.request_id != care_request.id:
        raise InvalidOtpError("OTP session does not match the care request")
    issued_at = now or datetime.now(UTC)
    if _lock_request(session, care_request.id) is None:
        raise InvalidOtpError("Care request no longer exists")

    window_start = int((issued_at - _SEND_WINDOW).timestamp())
    recent_sent_at = [
        sent_at
        for sent_at in session.scalars(
            select(AuditLog.details["sent_at"].as_integer()).where(
                AuditLog.action == _SENT,
                AuditLog.entity_type == "care_request",
                AuditLog.entity_id == str(care_request.id),
                AuditLog.details["sent_at"].as_integer() > window_start,
            )
        ).all()
        if isinstance(sent_at, int)
    ]
    if len(recent_sent_at) >= MAX_SENDS_PER_HOUR:
        session.rollback()
        raise OtpRateLimitError(
            min(recent_sent_at) + int(_SEND_WINDOW.total_seconds()) - int(issued_at.timestamp())
        )

    code = _generate_code()
    session.add(
        AuditLog(
            actor_user_id=None,
            actor_kind="family",
            action=_SENT,
            entity_type="care_request",
            entity_id=str(care_request.id),
            ip=_audit_ip(client_ip),
            details={
                "session_id": claims.session_id,
                "code_hash": _code_hash(care_request.id, claims.session_id, code),
                "sent_at": int(issued_at.timestamp()),
                "expires_at": int((issued_at + OTP_LIFETIME).timestamp()),
            },
        )
    )
    session.commit()
    return code


def verify_otp(
    session: Session,
    care_request: CareRequest,
    claims: FamilySessionClaims,
    code: str,
    *,
    client_ip: str | None,
    now: datetime | None = None,
) -> None:
    """Check ``code`` for this session; raise :class:`InvalidOtpError` if not.

    Wrong codes count towards the five attempts only while a code is active:
    attempts against an expired, locked or already used code change nothing
    and write nothing, so they cannot be used to spam the audit log.
    """
    if claims.request_id != care_request.id:
        raise InvalidOtpError("OTP session does not match the care request")
    checked_at = now or datetime.now(UTC)
    if _lock_request(session, care_request.id) is None:
        raise InvalidOtpError("Care request no longer exists")

    latest = session.scalars(
        _sent_events(care_request.id)
        .where(AuditLog.details["session_id"].astext == claims.session_id)
        .order_by(AuditLog.id.desc())
        .limit(1)
    ).first()
    if latest is None:
        session.rollback()
        raise InvalidOtpError("No OTP was sent for this session")
    details = latest.details or {}
    expires_at = details.get("expires_at")
    stored_hash = details.get("code_hash")
    if not isinstance(expires_at, int) or not isinstance(stored_hash, str):
        session.rollback()
        raise InvalidOtpError("Stored OTP is unreadable")
    if expires_at <= int(checked_at.timestamp()):
        session.rollback()
        raise InvalidOtpError("OTP has expired")

    def count(action: str) -> int:
        statement = select(func.count(AuditLog.id)).where(
            AuditLog.action == action,
            AuditLog.entity_type == "care_request",
            AuditLog.entity_id == str(care_request.id),
            AuditLog.details["otp_id"].as_integer() == latest.id,
        )
        return int(session.scalar(statement) or 0)

    if count(_VERIFIED) or count(_FAILED) >= MAX_ATTEMPTS:
        session.rollback()
        raise InvalidOtpError("OTP is locked or already used")

    matches = hmac.compare_digest(_code_hash(care_request.id, claims.session_id, code), stored_hash)
    session.add(
        AuditLog(
            actor_user_id=None,
            actor_kind="family",
            action=_VERIFIED if matches else _FAILED,
            entity_type="care_request",
            entity_id=str(care_request.id),
            ip=_audit_ip(client_ip),
            details={"otp_id": latest.id, "session_id": claims.session_id},
        )
    )
    session.commit()
    if not matches:
        raise InvalidOtpError("Wrong OTP code")

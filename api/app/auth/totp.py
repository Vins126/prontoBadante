"""Staff enrollment and single-use challenges under the user's row lock."""

import base64
import hmac
from datetime import UTC, datetime, timedelta
from time import time

import pyotp
from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException
from pyotp.exceptions import OTPVerificationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import ip_or_none
from app.auth import tokens
from app.auth.passwords import requires_totp
from app.config import get_settings
from app.models import AuditLog, User

_MAX_FAILURES = 5  # per challenge
# Across challenges: who knows the password can open new ones and keep guessing codes.
_MAX_USER_FAILURES = 10
_WINDOW = timedelta(minutes=15)
_SUCCESS = ("auth.totp_enabled", "auth.totp_verified")


def _cipher(user: User) -> Fernet:
    key = get_settings().secret_key.get_secret_value().encode()
    derived = hmac.digest(key, b"totp:v1:" + user.id.bytes, "sha256")
    return Fernet(base64.urlsafe_b64encode(derived))


def _invalid() -> HTTPException:
    return HTTPException(401, "Invalid TOTP code or expired challenge")


def _check_challenge(session: Session, user: User, version: int) -> None:
    # Each new enrollment login discards the previous unconfirmed secret. Do not
    # let an older pending cookie read the new QR code or complete enrollment.
    if not user.totp_enabled:
        newer = select(AuditLog.id).where(
            AuditLog.actor_user_id == user.id,
            AuditLog.action == "auth.login",
            AuditLog.id > version,
        )
        if session.scalar(newer) is not None:
            raise _invalid()

    attempts = session.scalars(
        select(AuditLog.action).where(
            AuditLog.actor_user_id == user.id,
            AuditLog.entity_type == "totp_challenge",
            AuditLog.entity_id == str(version),
        )
    ).all()
    if len(attempts) >= _MAX_FAILURES or any(action in _SUCCESS for action in attempts):
        raise _invalid()


def _check_user_limit(session: Session, user: User) -> None:
    """Rolling limit per user. The caller holds the user's row lock, so it cannot be raced."""
    failures = select(AuditLog.id).where(
        AuditLog.actor_user_id == user.id,
        AuditLog.action == "auth.totp_failed",
        AuditLog.at > datetime.now(UTC) - _WINDOW,
    )
    if session.scalar(failures.offset(_MAX_USER_FAILURES - 1).limit(1)) is not None:
        raise HTTPException(429, "Too many login attempts")


def setup(session: Session, cookie: str | None) -> str:
    identity = tokens.verify_token(session, cookie, "totp_pending")
    if identity is None:
        if tokens.verify_token(session, cookie, "session"):
            raise HTTPException(403, "setup not allowed")
        raise _invalid()
    user, version = identity
    if not requires_totp(user) or user.totp_enabled:
        raise HTTPException(403, "setup not allowed")
    _check_challenge(session, user, version)
    cipher = _cipher(user)
    if user.totp_secret_encrypted is None:
        secret = pyotp.random_base32()
        user.totp_secret_encrypted = cipher.encrypt(secret.encode()).decode()
    else:
        try:
            secret = cipher.decrypt(user.totp_secret_encrypted).decode()
        except InvalidToken:
            raise _invalid() from None
    return pyotp.TOTP(secret, interval=30).provisioning_uri(
        name=user.email, issuer_name="prontoBadante"
    )


def verify(
    session: Session, challenge: str, code: str, client_ip: str | None = None
) -> tuple[User, int]:
    identity = tokens.verify_token(session, challenge, "challenge")
    if identity is None:
        raise _invalid()
    user, version = identity
    if not requires_totp(user):
        raise _invalid()
    _check_challenge(session, user, version)
    _check_user_limit(session, user)

    event = AuditLog(
        actor_user_id=user.id,
        actor_kind="user",
        action="auth.totp_failed",
        entity_type="totp_challenge",
        entity_id=str(version),
        ip=ip_or_none(client_ip),
    )
    now = time()
    step = None
    if user.totp_secret_encrypted and code.isascii():
        try:
            secret = _cipher(user).decrypt(user.totp_secret_encrypted).decode()
            step = pyotp.TOTP(secret, interval=30).verify_and_get_timecode(
                code, for_time=now, valid_window=1
            )
        except (InvalidToken, OTPVerificationError):
            pass

    # Store only the matching counter, never the submitted code. Check it across
    # all challenges for this user, including the first successful enrollment.
    last_step = session.scalar(
        select(AuditLog.details["step"].as_integer())
        .where(AuditLog.actor_user_id == user.id, AuditLog.action.in_(_SUCCESS))
        .order_by(AuditLog.id.desc())
        .limit(1)
    )
    if step is None or (last_step is not None and step <= last_step):
        session.add(event)
        session.commit()
        raise _invalid()

    event.action = "auth.totp_verified" if user.totp_enabled else "auth.totp_enabled"
    event.details = {"step": step}
    session.add(event)
    user.totp_enabled = True
    user.last_login_at = datetime.fromtimestamp(now, UTC)
    return user, version

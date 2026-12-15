"""Argon2 verification and a rolling, per-email limit shared by API workers."""

import hmac
import secrets
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import AuditLog, User
from app.models.enums import Role

_hasher = PasswordHasher()
_dummy_hash = _hasher.hash(secrets.token_urlsafe())
_WINDOW = timedelta(minutes=15)
_MAX_FAILURES = 5


def _limited(session: Session, email_key: bytes) -> bool:
    # Serialize the count and audit insert even for addresses without a users row.
    lock_id = int.from_bytes(email_key[:8], signed=True)
    session.execute(select(func.pg_advisory_xact_lock(lock_id)))
    failures = select(AuditLog.id).where(
        AuditLog.action == "auth.login",
        AuditLog.at > datetime.now(UTC) - _WINDOW,
        AuditLog.details["email_key"].as_string() == email_key.hex(),
        AuditLog.details["outcome"].as_string() == "failure",
    )
    return session.scalar(failures.offset(_MAX_FAILURES - 1).limit(1)) is not None


def requires_totp(user: User) -> bool:
    return user.role in (Role.ADMIN, Role.OPERATOR) and user.totp_enabled


def authenticate(session: Session, email: str, password: str) -> tuple[User, int]:
    """Commit rejected attempts here. The caller commits successful logins."""
    email = email.lower()
    key = get_settings().secret_key.get_secret_value().encode()
    email_key = hmac.digest(key, f"login:{email}".encode(), "sha256")
    audit = AuditLog(actor_kind="system", action="auth.login", entity_type="user")
    if _limited(session, email_key):
        audit.details = {"email_key": email_key.hex(), "outcome": "rate_limited"}
        session.add(audit)
        session.commit()
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many login attempts")

    # The DB enforces case-sensitive uniqueness. Fail closed on ambiguous addresses.
    users = session.scalars(
        select(User).where(func.lower(User.email) == email).limit(2).with_for_update()
    ).all()
    user = users[0] if len(users) == 1 else None
    if user:
        audit.entity_id = str(user.id)
    verified: bool
    try:
        verified = _hasher.verify(user.password_hash if user else _dummy_hash, password)
    except (VerificationError, InvalidHashError):
        verified = False

    if not verified or user is None or not user.is_active:
        audit.details = {"email_key": email_key.hex(), "outcome": "failure"}
        session.add(audit)
        session.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")

    if _hasher.check_needs_rehash(user.password_hash):
        user.password_hash = _hasher.hash(password)
    audit.actor_kind = "user"
    audit.actor_user_id = user.id
    audit.details = {"outcome": "challenge" if requires_totp(user) else "success"}
    session.add(audit)
    session.flush()
    return user, audit.id

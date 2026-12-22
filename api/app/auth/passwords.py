"""Argon2 verification and rolling login limits shared by API workers."""

import hmac
import secrets
from datetime import UTC, datetime, timedelta
from ipaddress import IPv6Address, IPv6Network, ip_address
from time import sleep

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from app.audit import ip_or_none
from app.config import get_settings
from app.models import AuditLog, User
from app.models.enums import Role

_hasher = PasswordHasher()
_dummy_hash = _hasher.hash(secrets.token_urlsafe())
_WINDOW = timedelta(minutes=15)
_MAX_PAIR_FAILURES = 5
_DELAY_AFTER_FAILURES = 20
_DELAY_SECONDS = 1


def peer(host: str | None) -> str:
    try:
        address = ip_address(host or "")
    except ValueError:
        return "unknown"
    if isinstance(address, IPv6Address):
        if address.ipv4_mapped:
            return str(address.ipv4_mapped)
        # One client usually holds a whole /64: count it as one peer, or each of its
        # addresses would get five fresh attempts.
        return str(IPv6Network((address, 64), strict=False))
    return str(address)


def email_key_of(email: str) -> str:
    """The address in the audit log, for counting attempts: a keyed hash, never the address."""
    key = get_settings().secret_key.get_secret_value().encode()
    return hmac.digest(key, f"login:{email.lower()}".encode(), "sha256").hex()


def _failure_counts(session: Session, email_key: str, pair_key: bytes) -> tuple[int, int]:
    # Serialize attempts for this pair even when the email has no users row.
    lock_id = int.from_bytes(pair_key[:8], signed=True)
    session.execute(select(func.pg_advisory_xact_lock(lock_id)))
    reset = aliased(AuditLog)
    same_pair = AuditLog.details["pair_key"].as_string() == pair_key.hex()
    failures = select(func.count().filter(same_pair), func.count()).where(
        AuditLog.action == "auth.login",
        AuditLog.at > datetime.now(UTC) - _WINDOW,
        AuditLog.details["email_key"].as_string() == email_key,
        AuditLog.details["outcome"].as_string() == "failure",
        # A new password by email starts again: whoever forgot the old one has just failed.
        AuditLog.id
        > select(func.coalesce(func.max(reset.id), 0))
        .where(
            reset.action == "auth.password_reset",
            reset.details["email_key"].as_string() == email_key,
        )
        .scalar_subquery(),
    )
    pair_count, email_count = session.execute(failures).one()
    return pair_count, email_count


def requires_totp(user: User) -> bool:
    return user.role in (Role.ADMIN, Role.OPERATOR)


def authenticate(session: Session, email: str, password: str, host: str | None) -> tuple[User, int]:
    """Commit rejected attempts here. The caller commits successful logins."""
    email = email.lower()
    key = get_settings().secret_key.get_secret_value().encode()
    email_key = email_key_of(email)
    # Keep raw IPs out of the audit log and avoid linking a peer across accounts.
    pair_key = hmac.digest(key, f"login-pair:{email_key}:{peer(host)}".encode(), "sha256")
    keys = {"email_key": email_key, "pair_key": pair_key.hex()}
    pair_count, email_count = _failure_counts(session, email_key, pair_key)
    if pair_count < _MAX_PAIR_FAILURES and email_count >= _DELAY_AFTER_FAILURES:
        # Release the connection and lock while waiting, then recheck for concurrent failures.
        session.rollback()
        sleep(_DELAY_SECONDS)
        pair_count, _ = _failure_counts(session, email_key, pair_key)

    audit = AuditLog(
        actor_kind="system", action="auth.login", entity_type="user", ip=ip_or_none(host)
    )
    if pair_count >= _MAX_PAIR_FAILURES:
        audit.details = {**keys, "outcome": "rate_limited"}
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
        audit.details = {**keys, "outcome": "failure"}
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

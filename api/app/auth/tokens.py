"""Signed cookies and short-lived staff challenges."""

import hmac
from time import time
from typing import Literal
from uuid import UUID

from fastapi import HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.passwords import requires_totp
from app.config import get_settings
from app.models import AuditLog, User

COOKIE = "pb_session"
USER_DISABLED = "admin.user_disabled"
SESSION_SECONDS = 8 * 60 * 60
CHALLENGE_SECONDS = 5 * 60
DEVICE_COOKIE_PREFIX = "pb_device_"
DEVICE_SECONDS = 30 * 24 * 60 * 60
Purpose = Literal["session", "challenge", "totp_pending"]


def _signature(user: User, purpose: Purpose, payload: str) -> str:
    # Bind to the current credentials without placing a password hash in the cookie.
    message = f"{purpose}:{payload}:{user.role}:{user.totp_enabled}:{user.password_hash}"
    key = get_settings().secret_key.get_secret_value().encode()
    return hmac.digest(key, message.encode(), "sha256").hex()


def issue_token(user: User, version: int, purpose: Purpose) -> str:
    lifetime = SESSION_SECONDS if purpose == "session" else CHALLENGE_SECONDS
    payload = f"{user.id}.{version}.{int(time()) + lifetime}"
    return f"{payload}.{_signature(user, purpose, payload)}"


def set_session_cookie(
    response: Response, user: User, version: int, *, pending: bool = False
) -> None:
    purpose: Purpose = "totp_pending" if pending else "session"
    response.set_cookie(
        COOKIE,
        issue_token(user, version, purpose),
        max_age=CHALLENGE_SECONDS if pending else SESSION_SECONDS,
        httponly=True,
        secure=get_settings().secure_cookies,
        samesite="lax",
    )


def device_cookie(user: User) -> str:
    # One cookie per account: two staff members can share a browser without evicting each other.
    return f"{DEVICE_COOKIE_PREFIX}{user.id.hex}"


def _device_signature(user: User, payload: str) -> str:
    # Bound to the password and to the authenticator secret: changing either forgets every device.
    message = f"device:{payload}:{user.password_hash}:{user.totp_secret_encrypted}"
    key = get_settings().secret_key.get_secret_value().encode()
    return hmac.digest(key, message.encode(), "sha256").hex()


def set_device_cookie(response: Response, user: User) -> None:
    """Remember this browser after a valid code: its next logins need only the password."""
    payload = f"{user.id}.{int(time()) + DEVICE_SECONDS}"
    response.set_cookie(
        device_cookie(user),
        f"{payload}.{_device_signature(user, payload)}",
        max_age=DEVICE_SECONDS,
        httponly=True,
        secure=get_settings().secure_cookies,
        samesite="lax",
    )


def is_trusted_device(user: User, token: str | None) -> bool:
    if not user.totp_enabled or not token or len(token) > 160 or not token.isascii():
        return False
    try:
        payload, signature = token.rsplit(".", 1)
        subject, expires = payload.split(".")
        if subject != str(user.id) or int(expires) <= time():
            return False
    except ValueError:
        return False
    return hmac.compare_digest(signature, _device_signature(user, payload))


def verify_token(session: Session, token: str | None, purpose: Purpose) -> tuple[User, int] | None:
    if not token or len(token) > 160 or not token.isascii():
        return None
    try:
        payload, signature = token.rsplit(".", 1)
        subject, version, expires = payload.split(".")
        user_id = UUID(subject)
        login_id = int(version)
        if int(expires) <= time():
            return None
    except ValueError:
        return None

    # Serialize setup and verification across workers before checking challenge state.
    user = session.get(User, user_id, with_for_update=purpose != "session")
    if user is None or not user.is_active or int(expires) <= time():
        return None
    if purpose == "session" and requires_totp(user) and not user.totp_enabled:
        # Pre-A2 staff cookies must not grant access after deployment.
        return None
    if not hmac.compare_digest(signature, _signature(user, purpose, payload)):
        return None

    # Each login audit ID is a unique version. Only later logout events can revoke it.
    revoked = select(AuditLog.id).where(
        AuditLog.id > login_id,
        AuditLog.actor_user_id == user_id,
        AuditLog.action == "auth.logout",
        AuditLog.entity_id == version,
    )
    # An account disabled and enabled again does not bring its old sessions back.
    disabled = select(AuditLog.id).where(
        AuditLog.id > login_id,
        AuditLog.action == USER_DISABLED,
        AuditLog.entity_id == subject,
    )
    if session.scalar(revoked.limit(1)) or session.scalar(disabled.limit(1)):
        return None
    return user, login_id


def session_identity(session: Session, token: str | None) -> tuple[User, int] | None:
    identity = verify_token(session, token, "session")
    if identity is None and verify_token(session, token, "totp_pending"):
        raise HTTPException(403, "TOTP setup required")
    return identity

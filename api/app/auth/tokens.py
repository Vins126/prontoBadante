"""Signed cookies and short-lived staff challenges."""

import hmac
from time import time
from typing import Literal
from uuid import UUID

from fastapi import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import AuditLog, User

COOKIE = "pb_session"
SESSION_SECONDS = 8 * 60 * 60
CHALLENGE_SECONDS = 5 * 60
Purpose = Literal["session", "challenge"]


def _signature(user: User, purpose: Purpose, payload: str) -> str:
    # Bind to the current credentials without placing a password hash in the cookie.
    message = f"{purpose}:{payload}:{user.role}:{user.totp_enabled}:{user.password_hash}"
    key = get_settings().secret_key.get_secret_value().encode()
    return hmac.digest(key, message.encode(), "sha256").hex()


def issue_token(user: User, version: int, purpose: Purpose) -> str:
    lifetime = SESSION_SECONDS if purpose == "session" else CHALLENGE_SECONDS
    payload = f"{user.id}.{version}.{int(time()) + lifetime}"
    return f"{payload}.{_signature(user, purpose, payload)}"


def set_session_cookie(response: Response, user: User, version: int) -> None:
    response.set_cookie(
        COOKIE,
        issue_token(user, version, "session"),
        max_age=SESSION_SECONDS,
        httponly=True,
        secure=True,
        samesite="lax",
    )


def verify_token(session: Session, token: str | None, purpose: Purpose) -> tuple[User, int] | None:
    if not token or not token.isascii():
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

    user = session.get(User, user_id)
    if user is None or not user.is_active:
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
    if session.scalar(revoked) is not None:
        return None
    return user, login_id

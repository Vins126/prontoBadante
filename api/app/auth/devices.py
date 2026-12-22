"""Browsers that skip the second factor for 30 days (#117), which staff can see and revoke (#120).

The cookie is signed and names a row of `remembered_devices`: without the row it is worth nothing.
"""

import hmac
import re
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import RememberedDevice, User

COOKIE_PREFIX = "pb_device_"
LIFETIME = timedelta(days=30)
# First match wins: Edge and Opera also say Chrome, Chrome also says Safari.
_BROWSERS = (
    ("Edg", "Edge"),
    ("OPR/", "Opera"),
    ("Firefox/", "Firefox"),
    ("FxiOS/", "Firefox"),
    ("CriOS/", "Chrome"),
    ("Chrome/", "Chrome"),
    ("Safari/", "Safari"),
)
_SYSTEMS = (
    ("iPhone", "iPhone"),
    ("iPad", "iPad"),
    ("Android", "Android"),
    ("Windows", "Windows"),
    ("Macintosh", "Mac"),
    ("CrOS", "Chromebook"),
    ("Linux", "Linux"),
)


def cookie_name(user: User) -> str:
    # One cookie per account: two staff members can share a browser without evicting each other.
    return f"{COOKIE_PREFIX}{user.id.hex}"


def describe(user_agent: str | None) -> str:
    """ "Safari su Mac": enough to recognise it. The full user agent is not kept."""
    text = user_agent or ""
    browser = next((name for mark, name in _BROWSERS if mark in text), "Browser")
    system = next((name for mark, name in _SYSTEMS if mark in text), None)
    return f"{browser} su {system}" if system else browser


def _signature(user: User, payload: str) -> str:
    # Bound to the password and to the authenticator secret: changing either forgets every device.
    message = f"device:{payload}:{user.password_hash}:{user.totp_secret_encrypted}"
    key = get_settings().secret_key.get_secret_value().encode()
    return hmac.digest(key, message.encode(), "sha256").hex()


def remember(
    session: Session, response: Response, user: User, user_agent: str | None, old: str | None
) -> RememberedDevice:
    """After a valid code: the next logins on this browser need only the password."""
    if previous := find(session, user, old):
        session.delete(previous)  # the same browser, remembered again
    now = datetime.now(UTC)
    device = RememberedDevice(
        id=uuid.uuid4(), user_id=user.id, label=describe(user_agent), expires_at=now + LIFETIME
    )
    session.add(device)
    payload = f"{user.id}.{device.id}"
    response.set_cookie(
        cookie_name(user),
        f"{payload}.{_signature(user, payload)}",
        max_age=int(LIFETIME.total_seconds()),
        httponly=True,
        secure=get_settings().secure_cookies,
        samesite="lax",
    )
    return device


def find(session: Session, user: User, cookie: str | None) -> RememberedDevice | None:
    """The device this browser is remembered as, if it still counts."""
    if not user.totp_enabled or not cookie or len(cookie) > 160 or not cookie.isascii():
        return None
    # Three parts since #120: a cookie of before is asked for the code once.
    if not re.fullmatch(r"[0-9a-f-]{36}\.[0-9a-f-]{36}\.[0-9a-f]{64}", cookie):
        return None
    payload, signature = cookie.rsplit(".", 1)
    subject, device_id = payload.split(".")
    if subject != str(user.id) or not hmac.compare_digest(signature, _signature(user, payload)):
        return None
    try:
        key = uuid.UUID(device_id)
    except ValueError:
        return None
    return session.scalar(
        select(RememberedDevice).where(
            RememberedDevice.id == key,
            RememberedDevice.user_id == user.id,
            RememberedDevice.expires_at > datetime.now(UTC),
        )
    )


def of_user(session: Session, user_id: uuid.UUID) -> list[RememberedDevice]:
    return list(
        session.scalars(
            select(RememberedDevice)
            .where(
                RememberedDevice.user_id == user_id,
                RememberedDevice.expires_at > datetime.now(UTC),
            )
            .order_by(RememberedDevice.last_used_at.desc(), RememberedDevice.id)
        )
    )


def forget(session: Session, user_id: uuid.UUID, device_id: uuid.UUID | None = None) -> int:
    """One device of this user, or all of them. The caller commits."""
    stmt = delete(RememberedDevice).where(RememberedDevice.user_id == user_id)
    if device_id is not None:
        stmt = stmt.where(RememberedDevice.id == device_id)
    return len(session.scalars(stmt.returning(RememberedDevice.id)).all())


def forget_expired(session: Session) -> int:
    limit = RememberedDevice.expires_at <= datetime.now(UTC)
    return len(
        session.scalars(delete(RememberedDevice).where(limit).returning(RememberedDevice.id)).all()
    )

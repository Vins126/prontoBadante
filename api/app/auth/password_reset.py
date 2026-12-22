"""A new password by email: a signed link, valid for 30 minutes and for one change.

The link is bound to the current password hash, so it dies as soon as the password changes, and so
do the open sessions and the remembered browsers (`tokens.py`). The second factor stays as it is.
"""

import hmac
import logging
import uuid
from datetime import UTC, datetime, timedelta
from time import time

from argon2 import PasswordHasher
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit import ip_or_none
from app.auth import devices
from app.auth.passwords import email_key_of, peer
from app.config import get_settings
from app.db import get_engine
from app.mail import MailError, send_email
from app.models import AuditLog, User

log = logging.getLogger("auth")

LINK_MINUTES = 30
_WINDOW = timedelta(hours=1)
_MAX_PER_EMAIL = 3
_MAX_PER_PEER = 20
_hasher = PasswordHasher()


def _sign(user: User, payload: str) -> str:
    key = get_settings().secret_key.get_secret_value().encode()
    message = f"password_reset:{payload}:{user.password_hash}"
    return hmac.digest(key, message.encode(), "sha256").hex()


def create_token(user: User) -> str:
    payload = f"{user.id}.{int(time()) + LINK_MINUTES * 60}"
    return f"{payload}.{_sign(user, payload)}"


def _user_of(session: Session, token: str) -> User | None:
    if len(token) > 160 or not token.isascii():
        return None
    try:
        payload, signature = token.rsplit(".", 1)
        subject, expires = payload.split(".")
        if int(expires) <= time():
            return None
        user = session.get(User, uuid.UUID(subject), with_for_update=True)
    except ValueError:
        return None
    if user is None or not user.is_active:
        return None
    return user if hmac.compare_digest(signature, _sign(user, payload)) else None


def allow_request(session: Session, email: str, host: str | None) -> None:
    """Counts every request, for addresses that exist or not: the answer never tells which."""
    key = get_settings().secret_key.get_secret_value().encode()
    email_key = email_key_of(email)
    peer_key = hmac.digest(key, f"reset-peer:{peer(host)}".encode(), "sha256").hex()
    # Always in this order: two requests cannot wait for each other.
    for name in sorted((email_key, peer_key)):
        lock_id = int.from_bytes(bytes.fromhex(name)[:8], signed=True)
        session.execute(select(func.pg_advisory_xact_lock(lock_id)))
    by_email = AuditLog.details["email_key"].as_string() == email_key
    by_peer = AuditLog.details["peer_key"].as_string() == peer_key
    counts = select(func.count().filter(by_email), func.count().filter(by_peer)).where(
        AuditLog.action == "auth.password_reset_requested",
        AuditLog.at > datetime.now(UTC) - _WINDOW,
    )
    same_email, same_peer = session.execute(counts).one()
    if same_email >= _MAX_PER_EMAIL or same_peer >= _MAX_PER_PEER:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many password reset requests")
    session.add(
        AuditLog(
            actor_kind="system",
            action="auth.password_reset_requested",
            entity_type="user",
            ip=ip_or_none(host),
            details={"email_key": email_key, "peer_key": peer_key},
        )
    )
    session.commit()


def send_link(email: str) -> None:
    """Runs after the answer: whether the address exists does not show in how long it takes."""
    with Session(get_engine()) as session:
        users = session.scalars(
            select(User).where(func.lower(User.email) == email.lower()).limit(2)
        ).all()
        if len(users) != 1 or not users[0].is_active:
            return
        address, token = users[0].email, create_token(users[0])
    # After "#": browsers never send that part to a server, so it stays out of every log.
    link = f"{get_settings().web_base_url.rstrip('/')}/login/nuova-password#{token}"
    body = (
        "Ciao,\n\n"
        "qualcuno ha chiesto una nuova password per il tuo account prontoBadante.\n"
        f"Per sceglierla apri questo link entro {LINK_MINUTES} minuti:\n\n{link}\n\n"
        "Se non sei stato tu, ignora questa email: la password resta quella di prima.\n"
    )
    try:
        send_email(address, "prontoBadante: scegli una nuova password", body)
    except MailError as exc:
        log.warning("new account link: %s", exc)


def set_password(session: Session, token: str, password: str, host: str | None) -> str:
    """Changes the password and returns the address to warn. The caller commits."""
    user = _user_of(session, token)
    if user is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "reset link is invalid or expired")
    user.password_hash = _hasher.hash(password)
    devices.forget(session, user.id)
    session.add(
        AuditLog(
            actor_user_id=user.id,
            actor_kind="user",
            action="auth.password_reset",
            entity_type="user",
            entity_id=str(user.id),
            ip=ip_or_none(host),
            # Whoever forgot the password has just failed a few times: start counting again.
            details={"email_key": email_key_of(user.email)},
        )
    )
    return user.email


def send_changed_notice(email: str) -> None:
    body = (
        "Ciao,\n\n"
        "la password del tuo account prontoBadante è stata cambiata.\n"
        "Se non sei stato tu, avvisa subito chi gestisce il servizio.\n"
    )
    try:
        send_email(email, "prontoBadante: password cambiata", body)
    except MailError as exc:
        log.warning("account change notice: %s", exc)

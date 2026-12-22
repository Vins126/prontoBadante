"""Signed family magic-link and session tokens.

Both tokens are compact ``payload.signature`` pairs. The payload is JSON encoded
with base64url and signed with HMAC-SHA256 using ``SECRET_KEY``. They deliberately
contain no personal or health data: only the purpose, the care-request id and
the issue/expiry timestamps. The session token additionally carries a random
session id (so an OTP can be bound to one session) and whether that session has
verified an OTP. A magic-link token cannot be used as a session cookie and
vice versa, because the purposes differ.
"""

import base64
import binascii
import hashlib
import hmac
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from app.config import get_settings

PURPOSE = "family"
SESSION_PURPOSE = "family_session"
ASK_PURPOSE = "caregiver_ask"
FAMILY_COOKIE = "pb_family"
TOKEN_LIFETIME = timedelta(days=7)
# As long as the email link: the session shows nothing the link does not already open (the status
# of one request), and a family that comes back the next day must not ask for a new link.
SESSION_LIFETIME = TOKEN_LIFETIME
# A verified OTP is meant for more sensitive data: that session stays short.
OTP_SESSION_LIFETIME = timedelta(hours=2)
# The question to a caregiver (#85): a family is waiting, so it expires sooner.
ASK_LIFETIME = timedelta(days=3)
_CLOCK_SKEW = timedelta(minutes=1)
# Real tokens are well under 300 characters; refuse anything huge before
# spending CPU on signature checks or JSON decoding.
_MAX_TOKEN_LENGTH = 1024


class InvalidFamilyTokenError(ValueError):
    """Raised when a family token is malformed, forged or expired."""


@dataclass(frozen=True)
class FamilySessionClaims:
    """Verified contents of a family session cookie."""

    request_id: uuid.UUID
    session_id: str
    issued_at: datetime
    expires_at: datetime
    otp_verified: bool


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    try:
        return base64.urlsafe_b64decode(f"{value}{padding}".encode("ascii"))
    except (UnicodeEncodeError, binascii.Error, ValueError) as exc:
        raise InvalidFamilyTokenError("Malformed family token") from exc


def _secret(secret: str | None) -> bytes:
    value = secret if secret is not None else get_settings().secret_key.get_secret_value()
    return value.encode("utf-8")


def _signature(payload_part: str, secret: str | None) -> str:
    digest = hmac.new(_secret(secret), payload_part.encode("ascii"), hashlib.sha256).digest()
    return _b64encode(digest)


def _encode_token(payload: dict[str, Any], secret: str | None) -> str:
    payload_part = _b64encode(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    return f"{payload_part}.{_signature(payload_part, secret)}"


def _decode_token(token: str, secret: str | None) -> dict[str, Any]:
    if not token or len(token) > _MAX_TOKEN_LENGTH:
        raise InvalidFamilyTokenError("Malformed family token")
    try:
        payload_part, signature = token.split(".", maxsplit=1)
    except ValueError as exc:
        raise InvalidFamilyTokenError("Malformed family token") from exc
    if not payload_part or not signature:
        raise InvalidFamilyTokenError("Malformed family token")
    try:
        payload_part.encode("ascii")
        signature.encode("ascii")
    except UnicodeEncodeError as exc:
        raise InvalidFamilyTokenError("Malformed family token") from exc
    if not hmac.compare_digest(signature, _signature(payload_part, secret)):
        raise InvalidFamilyTokenError("Invalid family token signature")

    try:
        payload = json.loads(_b64decode(payload_part))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InvalidFamilyTokenError("Malformed family token payload") from exc
    if not isinstance(payload, dict):
        raise InvalidFamilyTokenError("Malformed family token payload")
    return payload


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


def _timestamps(
    payload: dict[str, Any], now: datetime | None, id_key: str = "request_id"
) -> tuple[datetime, datetime, uuid.UUID]:
    current = _aware(now or datetime.now(UTC))
    try:
        issued_at = datetime.fromtimestamp(int(payload["iat"]), tz=UTC)
        expires_at = datetime.fromtimestamp(int(payload["exp"]), tz=UTC)
        subject_id = uuid.UUID(str(payload[id_key]))
    except (KeyError, TypeError, ValueError, OverflowError, OSError) as exc:
        raise InvalidFamilyTokenError("Malformed family token payload") from exc

    if issued_at > current + _CLOCK_SKEW:
        raise InvalidFamilyTokenError("Family token is not valid yet")
    if expires_at <= current:
        raise InvalidFamilyTokenError("Family token has expired")
    return issued_at, expires_at, subject_id


def create_family_token(
    request_id: uuid.UUID,
    *,
    now: datetime | None = None,
    secret: str | None = None,
) -> str:
    """Create a reusable magic-link token for ``request_id``, valid for seven days."""
    issued_at = _aware(now or datetime.now(UTC))
    payload: dict[str, Any] = {
        "purpose": PURPOSE,
        "request_id": str(request_id),
        "iat": int(issued_at.timestamp()),
        "exp": int((issued_at + TOKEN_LIFETIME).timestamp()),
    }
    return _encode_token(payload, secret)


def verify_family_token(
    token: str,
    *,
    now: datetime | None = None,
    secret: str | None = None,
) -> uuid.UUID:
    """Verify a magic-link token and return the care-request id it belongs to."""
    payload = _decode_token(token, secret)
    if payload.get("purpose") != PURPOSE:
        raise InvalidFamilyTokenError("Invalid family token purpose")
    return _timestamps(payload, now)[2]


def create_ask_token(
    match_id: uuid.UUID,
    ask_id: uuid.UUID,
    *,
    now: datetime | None = None,
    secret: str | None = None,
) -> str:
    """The link a caregiver gets by email. `ask_id` makes it work for one answer only."""
    issued_at = _aware(now or datetime.now(UTC))
    payload: dict[str, Any] = {
        "purpose": ASK_PURPOSE,
        "match_id": str(match_id),
        "ask_id": str(ask_id),
        "iat": int(issued_at.timestamp()),
        "exp": int((issued_at + ASK_LIFETIME).timestamp()),
    }
    return _encode_token(payload, secret)


def verify_ask_token(
    token: str,
    *,
    now: datetime | None = None,
    secret: str | None = None,
) -> tuple[uuid.UUID, uuid.UUID]:
    """Return ``(match_id, ask_id)``; the caller checks that the question is still open."""
    payload = _decode_token(token, secret)
    if payload.get("purpose") != ASK_PURPOSE:
        raise InvalidFamilyTokenError("Invalid token purpose")
    match_id = _timestamps(payload, now, "match_id")[2]
    try:
        return match_id, uuid.UUID(str(payload["ask_id"]))
    except (KeyError, ValueError) as exc:
        raise InvalidFamilyTokenError("Malformed token payload") from exc


def issue_family_session(
    request_id: uuid.UUID,
    *,
    session_id: str | None = None,
    otp_verified: bool = False,
    issued_at: datetime | None = None,
    expires_at: datetime | None = None,
    now: datetime | None = None,
    secret: str | None = None,
) -> tuple[str, FamilySessionClaims]:
    """Create a session cookie value bound to ``request_id``.

    Passing the previous ``issued_at``/``expires_at`` re-issues the same
    session (for example after OTP verification) without extending it.
    """
    issued = _aware(issued_at or now or datetime.now(UTC))
    expires = _aware(expires_at or issued + SESSION_LIFETIME)
    claims = FamilySessionClaims(
        request_id=request_id,
        session_id=session_id or str(uuid.uuid4()),
        issued_at=issued,
        expires_at=expires,
        otp_verified=otp_verified,
    )
    payload: dict[str, Any] = {
        "purpose": SESSION_PURPOSE,
        "request_id": str(claims.request_id),
        "session_id": claims.session_id,
        "otp_verified": claims.otp_verified,
        "iat": int(claims.issued_at.timestamp()),
        "exp": int(claims.expires_at.timestamp()),
    }
    return _encode_token(payload, secret), claims


def verify_family_session_token(
    token: str,
    *,
    now: datetime | None = None,
    secret: str | None = None,
) -> FamilySessionClaims:
    """Verify a session cookie value and return its claims."""
    payload = _decode_token(token, secret)
    if payload.get("purpose") != SESSION_PURPOSE:
        raise InvalidFamilyTokenError("Invalid family token purpose")
    issued_at, expires_at, request_id = _timestamps(payload, now)
    if expires_at - issued_at > SESSION_LIFETIME + _CLOCK_SKEW:
        raise InvalidFamilyTokenError("Family session lasts too long")
    try:
        session_id = str(uuid.UUID(str(payload["session_id"])))
    except (KeyError, TypeError, ValueError) as exc:
        raise InvalidFamilyTokenError("Malformed family token payload") from exc
    otp_verified = payload.get("otp_verified")
    if not isinstance(otp_verified, bool):
        raise InvalidFamilyTokenError("Malformed family token payload")
    return FamilySessionClaims(
        request_id=request_id,
        session_id=session_id,
        issued_at=issued_at,
        expires_at=expires_at,
        otp_verified=otp_verified,
    )

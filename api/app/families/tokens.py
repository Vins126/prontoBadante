"""Signed family magic-link tokens.

The token is a compact ``payload.signature`` pair. The payload is JSON encoded
with base64url and signed with HMAC-SHA256 using ``SECRET_KEY``. It deliberately
contains no personal or health data: only the purpose, the care-request id and
the issue/expiry timestamps. C2 verifies tokens with :func:`verify_family_token`.
"""

import base64
import binascii
import hashlib
import hmac
import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from app.config import get_settings

PURPOSE = "family"
TOKEN_LIFETIME = timedelta(days=7)
_CLOCK_SKEW = timedelta(minutes=1)


class InvalidFamilyTokenError(ValueError):
    """Raised when a family magic-link token is malformed, forged or expired."""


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


def create_family_token(
    request_id: uuid.UUID,
    *,
    now: datetime | None = None,
    secret: str | None = None,
) -> str:
    """Create a reusable magic-link token for ``request_id``, valid for seven days."""
    issued_at = now or datetime.now(UTC)
    if issued_at.tzinfo is None:
        issued_at = issued_at.replace(tzinfo=UTC)
    payload: dict[str, Any] = {
        "purpose": PURPOSE,
        "request_id": str(request_id),
        "iat": int(issued_at.timestamp()),
        "exp": int((issued_at + TOKEN_LIFETIME).timestamp()),
    }
    payload_part = _b64encode(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    return f"{payload_part}.{_signature(payload_part, secret)}"


def verify_family_token(
    token: str,
    *,
    now: datetime | None = None,
    secret: str | None = None,
) -> uuid.UUID:
    """Verify a magic-link token and return the care-request id it belongs to."""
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
    if not isinstance(payload, dict) or payload.get("purpose") != PURPOSE:
        raise InvalidFamilyTokenError("Invalid family token purpose")

    current = now or datetime.now(UTC)
    if current.tzinfo is None:
        current = current.replace(tzinfo=UTC)
    try:
        issued_at = datetime.fromtimestamp(int(payload["iat"]), tz=UTC)
        expires_at = datetime.fromtimestamp(int(payload["exp"]), tz=UTC)
        request_id = uuid.UUID(str(payload["request_id"]))
    except (KeyError, TypeError, ValueError, OverflowError, OSError) as exc:
        raise InvalidFamilyTokenError("Malformed family token payload") from exc

    if issued_at > current + _CLOCK_SKEW:
        raise InvalidFamilyTokenError("Family token is not valid yet")
    if expires_at <= current:
        raise InvalidFamilyTokenError("Family token has expired")
    return request_id

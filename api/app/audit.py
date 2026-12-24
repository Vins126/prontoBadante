"""One-line helper every lane uses to write `audit_logs` rows."""

import ipaddress
import json
import uuid

from fastapi import Request
from sqlalchemy.orm import Session

from app.models import AuditLog, User

_LIMITS = {"action": 60, "entity_type": 40, "entity_id": 64}


def ip_or_none(host: str | None) -> str | None:
    """`host` as stored in `audit_logs.ip` (INET), or None when it is not an IP address."""
    try:
        return str(ipaddress.ip_address(host or ""))
    except ValueError:
        return None


def request_ip(request: Request | None) -> str | None:
    """The socket peer, or None when it is not an IP address (the column is INET).

    X-Forwarded-For is not read: any client can forge it. Behind the proxy, run uvicorn with
    `--proxy-headers --forwarded-allow-ips=<proxy>` so that `request.client` is the real peer.
    """
    if request is None or request.client is None:
        return None
    return ip_or_none(request.client.host)


def audit(
    session: Session,
    actor: User | None,
    action: str,
    entity_type: str,
    entity_id: str | None,
    request: Request | None = None,
    **details: object,
) -> None:
    """Add an audit row to `session`. The caller commits it with its own change.

    `actor=None` records a system action. `details` is for ids, counts and enum values only:
    never health data, free text, passwords or contact data. Raises ValueError on values the
    table cannot hold, so the mistake shows up in tests, not as a database error in production.
    """
    _add(
        session,
        actor.id if actor else None,
        "user" if actor else "system",
        action,
        entity_type,
        entity_id,
        request,
        details,
    )


def audit_family(
    session: Session,
    action: str,
    entity_type: str,
    entity_id: str | None,
    request: Request | None = None,
    **details: object,
) -> None:
    """Same as `audit`, for what a family does from its own page, without an account."""
    _add(session, None, "family", action, entity_type, entity_id, request, details)


def _add(
    session: Session,
    actor_user_id: uuid.UUID | None,
    actor_kind: str,
    action: str,
    entity_type: str,
    entity_id: str | None,
    request: Request | None,
    details: dict[str, object],
) -> None:
    values = {"action": action, "entity_type": entity_type, "entity_id": entity_id}
    for name, value in values.items():
        if name != "entity_id" and not value:
            raise ValueError(f"{name} must not be empty")
        if value is not None and (len(value) > _LIMITS[name] or "\x00" in value):
            raise ValueError(f"{name} must be at most {_LIMITS[name]} characters, without NUL")
    payload = json.dumps(details, default=str)
    if "\\u0000" in payload:
        raise ValueError("details must not contain NUL characters")
    session.add(
        AuditLog(
            actor_user_id=actor_user_id,
            actor_kind=actor_kind,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            ip=request_ip(request),
            details=json.loads(payload) if details else None,
        )
    )

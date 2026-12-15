from typing import Any, NoReturn

from fastapi import HTTPException, status

PENDING: dict[int | str, dict[str, Any]] = {
    501: {"description": "Not implemented yet (see the spec named in `detail`)"}
}


def pending(spec: str) -> NoReturn:
    """Placeholder for contract endpoints not implemented yet. Remove when implementing."""
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, f"Not implemented yet: docs/specs/{spec}")

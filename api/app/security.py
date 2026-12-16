"""Authentication dependencies. CONTRACT: other lanes depend only on these signatures.

Tests can override the session lookup with
`app.dependency_overrides[current_user] = lambda: fake_user` (see tests/conftest.py).
"""

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.auth.tokens import COOKIE, session_identity
from app.db import get_session
from app.families.tokens import (
    FAMILY_COOKIE,
    InvalidFamilyTokenError,
    verify_family_session_token,
)
from app.models import CareRequest, User
from app.models.enums import Role


def current_user(request: Request, session: Annotated[Session, Depends(get_session)]) -> User:
    """Staff or caregiver from the session cookie (2FA completed for staff)."""
    identity = session_identity(session, request.cookies.get(COOKIE))
    if identity is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    return identity[0]


def require_role(*roles: Role) -> Callable[[User], User]:
    def checker(user: Annotated[User, Depends(current_user)]) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Forbidden")
        return user

    return checker


def current_family_request(
    request: Request, session: Annotated[Session, Depends(get_session)]
) -> CareRequest:
    """The request bound to the family's signed session cookie (spec C2).

    The cookie names exactly one care request, so a family can only ever
    read its own request; there is no id parameter to tamper with. Every
    failure (missing, forged, expired cookie, deleted request) is the same
    401, so the answer reveals nothing about other requests.
    """
    token = request.cookies.get(FAMILY_COOKIE)
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    try:
        claims = verify_family_session_token(token)
    except InvalidFamilyTokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated") from None
    care_request = session.get(CareRequest, claims.request_id)
    if care_request is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    # The OTP endpoints need the session id and expiry; keep the verified
    # claims where they can reach them without decoding the cookie again.
    request.state.family_session = claims
    return care_request


StaffUser = Annotated[User, Depends(require_role(Role.OPERATOR, Role.ADMIN))]
AdminUser = Annotated[User, Depends(require_role(Role.ADMIN))]
CaregiverUser = Annotated[User, Depends(require_role(Role.CAREGIVER))]
FamilyRequest = Annotated[CareRequest, Depends(current_family_request)]

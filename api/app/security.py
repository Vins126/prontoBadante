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
from app.models import CareRequest, User
from app.models.enums import Role


def current_user(request: Request, session: Annotated[Session, Depends(get_session)]) -> User:
    """Staff or caregiver from the session cookie (2FA completed for staff)."""
    identity = session_identity(session, request.cookies.get(COOKIE))
    if identity is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Accesso richiesto")
    return identity[0]


def require_role(*roles: Role) -> Callable[[User], User]:
    def checker(user: Annotated[User, Depends(current_user)]) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Accesso negato")
        return user

    return checker


def current_family_request() -> CareRequest:
    """The request bound to the family's signed magic-link session (spec C2)."""
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated (spec C2)")


StaffUser = Annotated[User, Depends(require_role(Role.OPERATOR, Role.ADMIN))]
AdminUser = Annotated[User, Depends(require_role(Role.ADMIN))]
CaregiverUser = Annotated[User, Depends(require_role(Role.CAREGIVER))]
FamilyRequest = Annotated[CareRequest, Depends(current_family_request)]

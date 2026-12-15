"""Authentication dependencies. CONTRACT: other lanes depend only on these signatures.

Implemented in lane A (docs/specs/A1-auth-login.md). Until then, tests override them with
`app.dependency_overrides[current_user] = lambda: fake_user` (see tests/conftest.py).
"""

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, status

from app.models import CareRequest, User
from app.models.enums import Role


def current_user() -> User:
    """Staff or caregiver from the session cookie (2FA completed for staff)."""
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated (spec A1)")


def require_role(*roles: Role) -> Callable[[User], User]:
    def checker(user: Annotated[User, Depends(current_user)]) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Forbidden")
        return user

    return checker


def current_family_request() -> CareRequest:
    """The request bound to the family's signed magic-link session (spec C2)."""
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated (spec C2)")


StaffUser = Annotated[User, Depends(require_role(Role.OPERATOR, Role.ADMIN))]
AdminUser = Annotated[User, Depends(require_role(Role.ADMIN))]
CaregiverUser = Annotated[User, Depends(require_role(Role.CAREGIVER))]
FamilyRequest = Annotated[CareRequest, Depends(current_family_request)]

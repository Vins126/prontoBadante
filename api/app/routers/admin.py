"""Lane A (users, audit) and lane E (dashboard, weights, LLM costs)."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.routers import PENDING, pending
from app.schemas.admin import (
    AuditEntryOut,
    DashboardOut,
    LlmCallOut,
    UserCreateIn,
    UserOut,
    WeightsIn,
    WeightsOut,
)
from app.schemas.common import Page
from app.security import AdminUser

router = APIRouter(prefix="/admin", tags=["admin"], responses=PENDING)


@router.get("/users")
def list_users(user: AdminUser) -> list[UserOut]:
    pending("A3-roles-audit-admin-users.md")


@router.post("/users", status_code=201)
def create_user(body: UserCreateIn, user: AdminUser) -> UserOut:
    pending("A3-roles-audit-admin-users.md")


@router.get("/audit")
def list_audit(
    user: AdminUser,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> Page[AuditEntryOut]:
    pending("A3-roles-audit-admin-users.md")


@router.get("/weights")
def get_weights(user: AdminUser) -> WeightsOut:
    pending("E4-admin-dashboard-weights.md")


@router.put("/weights")
def set_weights(body: WeightsIn, user: AdminUser) -> WeightsOut:
    """Creates a new version; previous matches keep the version they used."""
    pending("E4-admin-dashboard-weights.md")


@router.get("/dashboard")
def dashboard(user: AdminUser) -> DashboardOut:
    pending("E4-admin-dashboard-weights.md")


@router.get("/llm-calls")
def list_llm_calls(
    user: AdminUser,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> Page[LlmCallOut]:
    pending("E4-admin-dashboard-weights.md")

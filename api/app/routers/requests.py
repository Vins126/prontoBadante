"""Lane E: operator queue of care requests."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.models.enums import RequestStatus
from app.routers import PENDING, pending
from app.schemas.common import Page
from app.schemas.requests import CareRequestOut, CareRequestSummary
from app.security import StaffUser

router = APIRouter(prefix="/requests", tags=["requests"], responses=PENDING)


@router.get("")
def list_requests(
    user: StaffUser,
    status: RequestStatus | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Page[CareRequestSummary]:
    pending("E2-request-queue.md")


@router.get("/{request_id}")
def get_request(request_id: uuid.UUID, user: StaffUser) -> CareRequestOut:
    """Shows health-related data: writes an audit entry."""
    pending("E2-request-queue.md")


@router.post("/{request_id}/consent-confirmation")
def confirm_consent(request_id: uuid.UUID, user: StaffUser) -> CareRequestSummary:
    """Operator confirms the art. 9 consent at first contact -> status in_review."""
    pending("E2-request-queue.md")

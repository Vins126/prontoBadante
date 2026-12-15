"""Lane B: caregiver applications and operator review."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.caregivers.service import (
    CaregiverConflictError,
    CaregiverNotFoundError,
    CaregiverValidationError,
    caregiver_out,
    caregiver_summary,
    create_application,
    get_own_caregiver,
    replace_availabilities,
)
from app.db import get_session
from app.models.enums import CaregiverStatus
from app.routers import PENDING, pending
from app.schemas.caregivers import (
    AvailabilityIn,
    CaregiverApplicationIn,
    CaregiverOut,
    CaregiverReviewIn,
    CaregiverSummary,
    QualificationOut,
)
from app.schemas.common import Page
from app.security import CaregiverUser, StaffUser

router = APIRouter(prefix="/caregivers", tags=["caregivers"], responses=PENDING)


@router.post("/applications", status_code=201)
def apply(
    body: CaregiverApplicationIn,
    session: Annotated[Session, Depends(get_session)],
) -> CaregiverSummary:
    """Public: creates a caregiver account and a `candidate` profile."""
    try:
        caregiver = create_application(session, body)
    except CaregiverValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    except CaregiverConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    return caregiver_summary(caregiver)


@router.get("/me")
def my_profile(
    user: CaregiverUser,
    session: Annotated[Session, Depends(get_session)],
) -> CaregiverOut:
    try:
        caregiver = get_own_caregiver(session, user)
    except CaregiverNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    return caregiver_out(caregiver)


@router.put("/me/availabilities")
def update_my_availabilities(
    user: CaregiverUser,
    body: list[AvailabilityIn],
    session: Annotated[Session, Depends(get_session)],
) -> list[AvailabilityIn]:
    try:
        return replace_availabilities(session, user, body)
    except CaregiverValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    except CaregiverNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc


@router.get("")
def list_caregivers(
    user: StaffUser,
    status: CaregiverStatus | None = None,
    q: Annotated[str | None, Query(max_length=80)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Page[CaregiverSummary]:
    pending("B2-caregiver-review-api.md")


@router.get("/{caregiver_id}")
def get_caregiver(caregiver_id: uuid.UUID, user: StaffUser) -> CaregiverOut:
    pending("B2-caregiver-review-api.md")


@router.post("/{caregiver_id}/review")
def review_caregiver(
    caregiver_id: uuid.UUID, body: CaregiverReviewIn, user: StaffUser
) -> CaregiverSummary:
    pending("B2-caregiver-review-api.md")


@router.post("/{caregiver_id}/qualifications/{qualification_id}/verify")
def verify_qualification(
    caregiver_id: uuid.UUID, qualification_id: uuid.UUID, user: StaffUser
) -> QualificationOut:
    pending("B2-caregiver-review-api.md")

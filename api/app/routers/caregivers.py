"""Lane B: caregiver applications and operator review."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query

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
def apply(body: CaregiverApplicationIn) -> CaregiverSummary:
    """Public: creates a caregiver account and a `candidate` profile."""
    pending("B1-caregiver-application-api.md")


@router.get("/me")
def my_profile(user: CaregiverUser) -> CaregiverOut:
    pending("B1-caregiver-application-api.md")


@router.put("/me/availabilities")
def update_my_availabilities(
    user: CaregiverUser, body: list[AvailabilityIn]
) -> list[AvailabilityIn]:
    pending("B1-caregiver-application-api.md")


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

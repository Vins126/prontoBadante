"""Lane E: operator queue of care requests."""

import uuid
from collections.abc import Callable, Coroutine
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi import status as http_status
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from sqlalchemy import ColumnElement, case, func, select
from sqlalchemy.orm import Session, contains_eager, joinedload

from app.audit import audit
from app.db import get_session
from app.models import CareRecipient, CareRequest, Municipality, Requester
from app.models.enums import RequestStatus
from app.routers import PENDING
from app.schemas.common import Page, Period, Schedule
from app.schemas.requests import (
    CareRecipientIn,
    CareRequestOut,
    CareRequestSummary,
    RequesterIn,
)
from app.security import StaffUser

_SAFE_VALIDATION_LOCATIONS = {
    "path",
    "query",
    "status",
    "page",
    "size",
    "request_id",
}


class RequestQueueRoute(APIRoute):
    """Keep submitted query/path inputs out of validation error responses."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                return await handler(request)
            except RequestValidationError as exc:
                errors = []
                for error in exc.errors():
                    loc = [
                        part
                        if isinstance(part, int) or part in _SAFE_VALIDATION_LOCATIONS
                        else "field"
                        for part in error.get("loc", [])
                    ]
                    sanitized: dict[str, Any] = {
                        "loc": loc,
                        "msg": "invalid request parameter",
                        "type": error.get("type", "value_error"),
                        "input": None,
                    }
                    # Text in ctx can quote the submitted value; numeric limits cannot.
                    ctx = {
                        key: value
                        for key, value in (error.get("ctx") or {}).items()
                        if isinstance(value, int | float)
                    }
                    if ctx:
                        sanitized["ctx"] = ctx
                    errors.append(sanitized)
                raise RequestValidationError(errors) from None

        return handle


router = APIRouter(
    prefix="/requests",
    tags=["requests"],
    responses=PENDING,
    route_class=RequestQueueRoute,
)
DbSession = Annotated[Session, Depends(get_session)]


def _reject_request_body(request: Request) -> None:
    """Queue read/confirmation endpoints take no body; reject one before any side effect."""
    try:
        content_length = int(request.headers.get("content-length") or 0)
    except ValueError:
        content_length = 1
    if content_length > 0 or request.headers.get("transfer-encoding"):
        raise HTTPException(http_status.HTTP_413_CONTENT_TOO_LARGE, "request body not allowed")


# Project only summary fields, without loading contact details or health data.
_REQUEST_SUMMARY = (
    select(
        CareRequest.id,
        CareRequest.status,
        CareRequest.care_type,
        CareRecipient.municipality_code,
        Municipality.name.label("municipality_name"),
        Requester.prefers_phone_call,
        CareRequest.created_at,
        CareRequest.assigned_operator_id,
    )
    .join(CareRequest.care_recipient)
    .join(Municipality, Municipality.istat_code == CareRecipient.municipality_code)
    .join(CareRequest.requester)
)


def _care_request_out(care_request: CareRequest, municipality_name: str) -> CareRequestOut:
    requester = care_request.requester
    recipient = care_request.care_recipient
    return CareRequestOut(
        id=care_request.id,
        status=care_request.status,
        municipality_name=municipality_name,
        requester=RequesterIn(
            first_name=requester.first_name,
            last_name=requester.last_name,
            email=requester.email,
            phone=requester.phone,
            relationship_to_recipient=requester.relationship_to_recipient,
            prefers_phone_call=requester.prefers_phone_call,
        ),
        care_recipient=CareRecipientIn(
            first_name=recipient.first_name,
            birth_year=recipient.birth_year,
            municipality_code=recipient.municipality_code,
            functional_needs=list(recipient.functional_needs),
            languages=list(recipient.languages),
            diet=list(recipient.diet),
            cooking_habits=recipient.cooking_habits,
            religious_practices_to_respect=recipient.religious_practices_to_respect,
            pets_at_home=recipient.pets_at_home,
            smoking_ok=recipient.smoking_ok,
        ),
        care_type=care_request.care_type,
        schedule=Schedule(
            weekdays=list(care_request.weekdays),
            start_time=care_request.start_time,
            end_time=care_request.end_time,
        ),
        period=Period(
            start=care_request.start_date,
            end=care_request.end_date,
        ),
        private_room_available=care_request.private_room_available,
        needs_driver=care_request.needs_driver,
        intimate_care_gender_preference=care_request.intimate_care_gender_preference,
        free_text=care_request.free_text,
        consent_declared_at=care_request.consent_declared_at,
        consent_confirmed_at=care_request.consent_confirmed_at,
        created_at=care_request.created_at,
    )


@router.get("")
def list_requests(
    request: Request,
    response: Response,
    user: StaffUser,
    session: DbSession,
    status: RequestStatus | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Page[CareRequestSummary]:
    _reject_request_body(request)
    response.headers["Cache-Control"] = "no-store"

    conditions: list[ColumnElement[bool]] = []
    if status is not None:
        conditions.append(CareRequest.status == status)

    total = session.scalar(select(func.count()).select_from(CareRequest).where(*conditions)) or 0
    offset = (page - 1) * size
    if offset >= total:
        # Also keeps an absurd page number away from PostgreSQL's OFFSET.
        return Page[CareRequestSummary](items=[], total=total)

    submitted_first = case((CareRequest.status == RequestStatus.SUBMITTED, 0), else_=1)
    rows = session.execute(
        _REQUEST_SUMMARY.where(*conditions)
        .order_by(submitted_first, CareRequest.created_at.asc(), CareRequest.id.asc())
        .offset(offset)
        .limit(size)
    ).mappings()
    return Page[CareRequestSummary](
        items=[CareRequestSummary.model_validate(row) for row in rows],
        total=total,
    )


@router.get("/{request_id}")
def get_request(
    request: Request,
    response: Response,
    request_id: uuid.UUID,
    user: StaffUser,
    session: DbSession,
) -> CareRequestOut:
    """Shows health-related data: writes an audit entry."""
    _reject_request_body(request)
    row = session.execute(
        select(CareRequest, Municipality.name)
        .join(CareRequest.care_recipient)
        .join(Municipality, Municipality.istat_code == CareRecipient.municipality_code)
        .where(CareRequest.id == request_id)
        .options(
            joinedload(CareRequest.requester),
            contains_eager(CareRequest.care_recipient),
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, "Request not found")
    care_request, municipality_name = row

    # Build the response before committing the audit row: if either step fails,
    # staff do not receive health-related data without an audit trail.
    result = _care_request_out(care_request, municipality_name)
    audit(
        session,
        user,
        "request.viewed",
        "care_request",
        str(care_request.id),
        request,
        status=care_request.status.value,
    )
    session.commit()
    response.headers["Cache-Control"] = "no-store"
    return result


@router.post("/{request_id}/consent-confirmation")
def confirm_consent(
    request: Request,
    response: Response,
    request_id: uuid.UUID,
    user: StaffUser,
    session: DbSession,
) -> CareRequestSummary:
    """Operator confirms the art. 9 consent at first contact -> status in_review."""
    _reject_request_body(request)
    care_request = session.scalar(
        select(CareRequest).where(CareRequest.id == request_id).with_for_update()
    )
    if care_request is None:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, "Request not found")
    if care_request.status is not RequestStatus.SUBMITTED:
        raise HTTPException(
            http_status.HTTP_409_CONFLICT,
            f"cannot confirm consent for request in status {care_request.status.value}",
        )

    care_request.status = RequestStatus.IN_REVIEW
    care_request.consent_confirmed_at = datetime.now(UTC)
    care_request.consent_confirmed_by = user.id
    care_request.assigned_operator_id = user.id

    audit(
        session,
        user,
        "request.consent_confirmed",
        "care_request",
        str(care_request.id),
        request,
        from_status=RequestStatus.SUBMITTED.value,
        to_status=RequestStatus.IN_REVIEW.value,
    )
    row = session.execute(_REQUEST_SUMMARY.where(CareRequest.id == request_id)).mappings().one()
    result = CareRequestSummary.model_validate(row)
    session.commit()
    response.headers["Cache-Control"] = "no-store"
    return result

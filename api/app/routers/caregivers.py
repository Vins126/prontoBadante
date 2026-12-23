"""Lane B: caregiver applications and operator review."""

import uuid
from collections.abc import Callable, Coroutine
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, Response
from fastapi import status as http_status
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from sqlalchemy.orm import Session

from app.caregivers.documents import (
    MAX_BYTES,
    ScannerUnavailableError,
    document_for_staff,
    own_document,
    remove_document,
    save_document,
)
from app.caregivers.profile import (
    add_qualification,
    confirm_skills,
    own_profile,
    remove_qualification,
    update_contacts,
    update_own_profile,
)
from app.caregivers.review import (
    CaregiverReviewConflictError,
    CaregiverReviewNotFoundError,
    CaregiverReviewValidationError,
)
from app.caregivers.review import (
    get_caregiver as get_caregiver_for_review,
)
from app.caregivers.review import (
    list_caregivers as list_caregivers_for_review,
)
from app.caregivers.review import (
    review_caregiver as review_caregiver_record,
)
from app.caregivers.review import (
    verify_qualification as verify_caregiver_qualification,
)
from app.caregivers.service import (
    CaregiverConflictError,
    CaregiverNotFoundError,
    CaregiverValidationError,
    create_application,
    replace_availabilities,
)
from app.db import get_session
from app.families.rate_limit import SlidingWindowRateLimiter
from app.models.enums import CaregiverStatus
from app.routers import PENDING
from app.schemas.caregivers import (
    AvailabilityIn,
    CaregiverApplicationIn,
    CaregiverContactsIn,
    CaregiverOut,
    CaregiverProfileIn,
    CaregiverReviewIn,
    CaregiverSummary,
    QualificationIn,
    QualificationOut,
)
from app.schemas.common import Page
from app.security import CaregiverUser, StaffUser

_SAFE_VALIDATION_LOCATIONS = {
    "body",
    "query",
    "path",
    "decision",
    "ccnl_level",
    "note",
    "status",
    "q",
    "page",
    "size",
    "caregiver_id",
    "qualification_id",
}


document_limiter = SlidingWindowRateLimiter(limit=30)
_FILE_TYPES = ("application/pdf", "image/jpeg", "image/png")
_FILE_RESPONSE: dict[int | str, dict[str, Any]] = {
    200: {
        "content": {t: {"schema": {"type": "string", "format": "binary"}} for t in _FILE_TYPES},
        "description": "The file",
    }
}


def _file(opened: tuple[str, bytes]) -> Response:
    content_type, content = opened
    extension = content_type.rpartition("/")[2]
    return Response(
        content,
        media_type=content_type,
        headers={
            "Content-Disposition": f'inline; filename="documento.{extension}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


class CaregiverReviewRoute(APIRoute):
    """Keep submitted caregiver data out of B2 validation errors."""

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
                        "msg": "invalid caregiver review data",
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


router = APIRouter(prefix="/caregivers", tags=["caregivers"], responses=PENDING)


# Public signup: each application creates an account and costs an argon2 hash.
application_limiter = SlidingWindowRateLimiter(limit=10, window_seconds=3600)


def rate_limit_applications(request: Request) -> None:
    ip = request.client.host if request.client is not None else "unknown"
    if not application_limiter.allow(ip):
        raise HTTPException(
            http_status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many applications, please try again later",
            headers={"Retry-After": str(application_limiter.retry_after_seconds(ip))},
        )


@router.post("/applications", status_code=201, dependencies=[Depends(rate_limit_applications)])
def apply(
    body: CaregiverApplicationIn,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
) -> CaregiverSummary:
    """Public: creates a caregiver account and a `candidate` profile."""
    host = request.client.host if request.client else None
    try:
        return create_application(session, body, client_ip=host)
    except CaregiverValidationError as exc:
        raise HTTPException(http_status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    except CaregiverConflictError as exc:
        raise HTTPException(http_status.HTTP_409_CONFLICT, str(exc)) from exc


@router.get("/me")
def my_profile(
    user: CaregiverUser,
    session: Annotated[Session, Depends(get_session)],
) -> CaregiverOut:
    try:
        return own_profile(session, user)
    except CaregiverNotFoundError as exc:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, str(exc)) from exc


@router.put("/me")
def update_my_profile(
    user: CaregiverUser,
    body: CaregiverProfileIn,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
) -> CaregiverOut:
    try:
        return update_own_profile(session, user, body, request)
    except CaregiverValidationError as exc:
        raise HTTPException(http_status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    except CaregiverNotFoundError as exc:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, str(exc)) from exc


@router.post("/me/qualifications", status_code=201)
def add_my_qualification(
    user: CaregiverUser,
    body: QualificationIn,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
) -> QualificationOut:
    """Unverified until an operator checks it in person."""
    try:
        return add_qualification(session, user, body, request)
    except CaregiverNotFoundError as exc:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, str(exc)) from exc


@router.delete("/me/qualifications/{qualification_id}", status_code=204)
def remove_my_qualification(
    user: CaregiverUser,
    qualification_id: uuid.UUID,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
) -> None:
    """409 for the last verified main one of an approved caregiver."""
    try:
        remove_qualification(session, user, qualification_id, request)
    except CaregiverNotFoundError as exc:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except CaregiverConflictError as exc:
        raise HTTPException(http_status.HTTP_409_CONFLICT, str(exc)) from exc


@router.put(
    "/me/qualifications/{qualification_id}/document",
    max_body_size=MAX_BYTES,
    responses={413: {"description": "More than 10 MB"}, 503: {"description": "No virus scanner"}},
)
def send_my_document(
    user: CaregiverUser,
    qualification_id: uuid.UUID,
    content: Annotated[bytes, Body(media_type="application/octet-stream")],
    request: Request,
    session: Annotated[Session, Depends(get_session)],
) -> QualificationOut:
    """The bytes of a PDF, JPEG or PNG. It takes the place of the file already there."""
    if not document_limiter.allow(str(user.id)):
        raise HTTPException(http_status.HTTP_429_TOO_MANY_REQUESTS, "too many files")
    try:
        return save_document(session, user, qualification_id, content, request)
    except CaregiverNotFoundError as exc:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except CaregiverConflictError as exc:
        raise HTTPException(http_status.HTTP_409_CONFLICT, str(exc)) from exc
    except CaregiverValidationError as exc:
        raise HTTPException(http_status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    except ScannerUnavailableError as exc:
        raise HTTPException(
            http_status.HTTP_503_SERVICE_UNAVAILABLE, "documents cannot be checked now"
        ) from exc


@router.get(
    "/me/qualifications/{qualification_id}/document",
    response_class=Response,
    responses=_FILE_RESPONSE,
)
def my_document(
    user: CaregiverUser,
    qualification_id: uuid.UUID,
    session: Annotated[Session, Depends(get_session)],
) -> Response:
    try:
        return _file(own_document(session, user, qualification_id))
    except CaregiverNotFoundError as exc:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except CaregiverConflictError as exc:
        raise HTTPException(http_status.HTTP_409_CONFLICT, str(exc)) from exc


@router.delete("/me/qualifications/{qualification_id}/document", status_code=204)
def remove_my_document(
    user: CaregiverUser,
    qualification_id: uuid.UUID,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
) -> None:
    try:
        remove_document(session, user, qualification_id, request)
    except CaregiverNotFoundError as exc:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except CaregiverConflictError as exc:
        raise HTTPException(http_status.HTTP_409_CONFLICT, str(exc)) from exc


@router.put("/me/availabilities")
def update_my_availabilities(
    user: CaregiverUser,
    body: list[AvailabilityIn],
    request: Request,
    session: Annotated[Session, Depends(get_session)],
) -> list[AvailabilityIn]:
    host = request.client.host if request.client else None
    try:
        return replace_availabilities(session, user, body, client_ip=host)
    except CaregiverValidationError as exc:
        raise HTTPException(http_status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    except CaregiverNotFoundError as exc:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, str(exc)) from exc


def _reject_request_body(request: Request) -> None:
    """B2 read/verify endpoints take no body; reject one before any side effect."""
    try:
        content_length = int(request.headers.get("content-length") or 0)
    except ValueError:
        content_length = 1
    if content_length > 0 or request.headers.get("transfer-encoding"):
        raise HTTPException(http_status.HTTP_413_CONTENT_TOO_LARGE, "request body not allowed")


def list_caregivers(
    request: Request,
    user: StaffUser,
    session: Annotated[Session, Depends(get_session)],
    status: CaregiverStatus | None = None,
    q: Annotated[str | None, Query(max_length=80)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Page[CaregiverSummary]:
    _reject_request_body(request)
    try:
        return list_caregivers_for_review(session, status=status, q=q, page=page, size=size)
    except CaregiverReviewValidationError as exc:
        raise HTTPException(http_status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc


def get_caregiver(
    request: Request,
    caregiver_id: uuid.UUID,
    user: StaffUser,
    session: Annotated[Session, Depends(get_session)],
) -> CaregiverOut:
    _reject_request_body(request)
    try:
        return get_caregiver_for_review(session, caregiver_id, user, request)
    except CaregiverReviewNotFoundError as exc:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, str(exc)) from exc


def review_caregiver(
    request: Request,
    caregiver_id: uuid.UUID,
    body: CaregiverReviewIn,
    user: StaffUser,
    session: Annotated[Session, Depends(get_session)],
) -> CaregiverSummary:
    try:
        return review_caregiver_record(session, caregiver_id, body, user, request)
    except CaregiverReviewNotFoundError as exc:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except CaregiverReviewConflictError as exc:
        raise HTTPException(http_status.HTTP_409_CONFLICT, str(exc)) from exc
    except CaregiverReviewValidationError as exc:
        raise HTTPException(http_status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc


def verify_qualification(
    request: Request,
    caregiver_id: uuid.UUID,
    qualification_id: uuid.UUID,
    user: StaffUser,
    session: Annotated[Session, Depends(get_session)],
) -> QualificationOut:
    _reject_request_body(request)
    try:
        return verify_caregiver_qualification(
            session, caregiver_id, qualification_id, user, request
        )
    except CaregiverReviewNotFoundError as exc:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, str(exc)) from exc


def qualification_document(
    request: Request,
    caregiver_id: uuid.UUID,
    qualification_id: uuid.UUID,
    user: StaffUser,
    session: Annotated[Session, Depends(get_session)],
) -> Response:
    """Every opening goes in the audit log."""
    _reject_request_body(request)
    try:
        return _file(document_for_staff(session, user, caregiver_id, qualification_id, request))
    except CaregiverNotFoundError as exc:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except CaregiverConflictError as exc:
        raise HTTPException(http_status.HTTP_409_CONFLICT, str(exc)) from exc


def update_caregiver_contacts(
    request: Request,
    caregiver_id: uuid.UUID,
    body: CaregiverContactsIn,
    user: StaffUser,
    session: Annotated[Session, Depends(get_session)],
) -> CaregiverOut:
    try:
        return update_contacts(session, caregiver_id, body, user, request)
    except CaregiverNotFoundError as exc:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, "caregiver not found") from exc
    except CaregiverConflictError as exc:
        raise HTTPException(http_status.HTTP_409_CONFLICT, str(exc)) from exc
    except CaregiverValidationError as exc:
        raise HTTPException(http_status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc


def check_caregiver_skills(
    request: Request,
    caregiver_id: uuid.UUID,
    user: StaffUser,
    session: Annotated[Session, Depends(get_session)],
) -> CaregiverOut:
    """The operator has looked at the skills the caregiver changed after the approval."""
    _reject_request_body(request)
    try:
        return confirm_skills(session, caregiver_id, user, request)
    except CaregiverNotFoundError as exc:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, "caregiver not found") from exc


# add_api_route is used only here so the B2 validation-error route class does
# not change the B1 endpoints that share this router.
router.add_api_route(
    "",
    list_caregivers,
    methods=["GET"],
    route_class_override=CaregiverReviewRoute,
)
router.add_api_route(
    "/{caregiver_id}",
    get_caregiver,
    methods=["GET"],
    route_class_override=CaregiverReviewRoute,
)
router.add_api_route(
    "/{caregiver_id}/review",
    review_caregiver,
    methods=["POST"],
    route_class_override=CaregiverReviewRoute,
    # Enough for a 2,000-character note even when JSON escapes every character.
    max_body_size=32_768,
)
router.add_api_route(
    "/{caregiver_id}/qualifications/{qualification_id}/verify",
    verify_qualification,
    methods=["POST"],
    route_class_override=CaregiverReviewRoute,
)
router.add_api_route(
    "/{caregiver_id}/qualifications/{qualification_id}/document",
    qualification_document,
    methods=["GET"],
    response_class=Response,
    responses=_FILE_RESPONSE,
    route_class_override=CaregiverReviewRoute,
)
router.add_api_route(
    "/{caregiver_id}/contacts",
    update_caregiver_contacts,
    methods=["PUT"],
    route_class_override=CaregiverReviewRoute,
)
router.add_api_route(
    "/{caregiver_id}/skills-check",
    check_caregiver_skills,
    methods=["POST"],
    route_class_override=CaregiverReviewRoute,
)

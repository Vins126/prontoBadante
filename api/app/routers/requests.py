"""Lane E: operator queue of care requests."""

import uuid
from collections.abc import Callable, Coroutine
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi import status as http_status
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from sqlalchemy import ColumnElement, and_, case, exists, func, or_, select, true
from sqlalchemy.orm import Session, contains_eager, joinedload

from app.addresses import address_of
from app.audit import audit
from app.costs import estimate_for
from app.db import get_session
from app.families.closing import close_request
from app.families.diary import (
    DiaryConflictError,
    NoteNotYoursError,
    add_note,
    assign,
    delete_note,
    read_diary,
)
from app.families.follow_up import (
    FamilyContactMailError,
    RequestConflictError,
    amend_request,
    contact_family,
    last_family_contact,
)
from app.families.replacement import replacements_of, start_replacement, was_placed
from app.families.service import FamilyRequestValidationError
from app.matching.alternatives import find_alternatives
from app.matching.why_not import why_not
from app.models import CareRecipient, CareRequest, Match, Municipality, Requester
from app.models.enums import RequestStatus
from app.routers import PENDING
from app.schemas.common import Period, Schedule
from app.schemas.requests import (
    REQUEST_GROUPS,
    AlternativesOut,
    AssignIn,
    CareRecipientIn,
    CareRequestOut,
    CareRequestQueue,
    CareRequestSummary,
    CareRequestTermsIn,
    CloseRequestIn,
    FamilyContactIn,
    FamilyContactOut,
    NoteIn,
    ReplacementIn,
    RequestDiaryOut,
    RequesterIn,
    RequestGroup,
    RequestGroupCounts,
    WhyNotOut,
)
from app.security import StaffUser

_SAFE_VALIDATION_LOCATIONS = {
    "path",
    "query",
    "status",
    "group",
    "q",
    "page",
    "size",
    "request_id",
    "body",
    "channel",
    "text",
    "operator_id",
    "note_id",
    "caregiver_id",
    "mine",
    "type",
    "message_it",
    "care_type",
    "schedule",
    "weekdays",
    "start_time",
    "end_time",
    "period",
    "start",
    "end",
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


# Project only summary fields: names, but no contact details and no care needs.
_REQUESTER_NAME = Requester.first_name + " " + Requester.last_name
# Only while its answer waits for the operator: later the status says it.
_FAMILY_ACCEPTED = (CareRequest.status == RequestStatus.OUTCOME_SENT) & exists().where(
    Match.request_id == CareRequest.id, Match.family_accepted_at.is_not(None)
)
_REQUEST_SUMMARY = (
    select(
        CareRequest.id,
        CareRequest.status,
        CareRequest.care_type,
        CareRecipient.municipality_code,
        Municipality.name.label("municipality_name"),
        Requester.prefers_phone_call,
        _REQUESTER_NAME.label("requester_name"),
        CareRecipient.first_name.label("care_recipient_first_name"),
        CareRequest.start_date,
        _FAMILY_ACCEPTED.label("family_accepted"),
        CareRequest.created_at,
        CareRequest.assigned_operator_id,
    )
    .join(CareRequest.care_recipient)
    .join(Municipality, Municipality.istat_code == CareRecipient.municipality_code)
    .join(CareRequest.requester)
)


def _care_request_out(
    session: Session, care_request: CareRequest, municipality_name: str
) -> CareRequestOut:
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
            address=address_of(recipient),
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
        can_be_replaced=was_placed(session, care_request),
        replaces_request_id=care_request.replaces_request_id,
        replacement_type=care_request.replacement_type,
        replacements=replacements_of(session, care_request.id),
        cost=estimate_for(care_request),
    )


def _search_condition(q: str) -> ColumnElement[bool]:
    """Every word must appear in a name or in the municipality, in any order."""
    return and_(
        *(
            or_(
                _REQUESTER_NAME.icontains(word, autoescape=True),
                CareRecipient.first_name.icontains(word, autoescape=True),
                Municipality.name.icontains(word, autoescape=True),
            )
            for word in q.split()
        )
    )


@router.get("")
def list_requests(
    request: Request,
    response: Response,
    user: StaffUser,
    session: DbSession,
    status: RequestStatus | None = None,
    group: RequestGroup | None = None,
    q: Annotated[
        str | None, Query(max_length=80, pattern=r"^[^\x00]*$", description="Name or municipality")
    ] = None,
    mine: Annotated[bool, Query(description="Only the ones assigned to who asks")] = False,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> CareRequestQueue:
    """Shows who asks for care, by name: writes an audit entry with the ids listed."""
    _reject_request_body(request)
    response.headers["Cache-Control"] = "no-store"

    searching = bool(q and q.strip())
    search = _search_condition(q) if q and searching else true()
    if mine:
        search = and_(search, CareRequest.assigned_operator_id == user.id)
    by_status: dict[RequestStatus, int] = {
        found: count
        for found, count in session.execute(
            select(CareRequest.status, func.count())
            .join(CareRequest.care_recipient)
            .join(Municipality, Municipality.istat_code == CareRecipient.municipality_code)
            .join(CareRequest.requester)
            .where(search)
            .group_by(CareRequest.status)
        )
    }
    counts = RequestGroupCounts(
        **{
            name.value: sum(by_status.get(member, 0) for member in members)
            for name, members in REQUEST_GROUPS.items()
        }
    )
    wanted = [
        member
        for member in (REQUEST_GROUPS[group] if group else RequestStatus)
        if status is None or member is status
    ]
    total = sum(by_status.get(member, 0) for member in wanted)
    offset = (page - 1) * size
    if offset >= total:
        # Also keeps an absurd page number away from PostgreSQL's OFFSET.
        return CareRequestQueue(items=[], total=total, counts=counts)

    submitted_first = case(
        (CareRequest.status == RequestStatus.SUBMITTED, 0), (_FAMILY_ACCEPTED, 0), else_=1
    )
    rows = session.execute(
        _REQUEST_SUMMARY.where(CareRequest.status.in_(wanted), search)
        .order_by(submitted_first, CareRequest.created_at.asc(), CareRequest.id.asc())
        .offset(offset)
        .limit(size)
    ).mappings()
    result = CareRequestQueue(
        items=[CareRequestSummary.model_validate(row) for row in rows],
        total=total,
        counts=counts,
    )
    audit(
        session,
        user,
        "request.listed",
        "care_request",
        None,
        request,
        group=group.value if group else None,
        searched=searching,  # never the searched text: it can be a name
        request_ids=[str(item.id) for item in result.items],
    )
    session.commit()
    return result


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
    result = _care_request_out(session, care_request, municipality_name)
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


@router.post("/{request_id}/replacement", status_code=201)
def create_replacement(
    request: Request,
    response: Response,
    request_id: uuid.UUID,
    body: ReplacementIn,
    user: StaffUser,
    session: DbSession,
) -> CareRequestSummary:
    """A new request with the same needs, without the caregiver who is away or has left.

    `submitted` when the consent has to be confirmed again, `in_review` otherwise. Audited.
    """
    try:
        created = start_replacement(session, request_id, body, user, request)
    except LookupError as exc:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, "Request not found") from exc
    except RequestConflictError as exc:
        raise HTTPException(http_status.HTTP_409_CONFLICT, str(exc)) from exc
    except FamilyRequestValidationError as exc:
        raise HTTPException(http_status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    response.headers["Cache-Control"] = "no-store"
    row = session.execute(_REQUEST_SUMMARY.where(CareRequest.id == created.id)).mappings().one()
    return CareRequestSummary.model_validate(row)


@router.get("/{request_id}/alternatives")
def get_alternatives(
    request: Request,
    response: Response,
    request_id: uuid.UUID,
    user: StaffUser,
    session: DbSession,
) -> AlternativesOut:
    """Closest caregivers when none meets every requirement, with each difference.

    Computed by code, no LLM. Shows health-related data (needed skills): writes an audit entry.
    """
    _reject_request_body(request)
    try:
        found = find_alternatives(session, request_id)
    except LookupError as exc:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, "Request not found") from exc
    result = AlternativesOut(
        matching_now=found.matching_now,
        alternatives=found.alternatives,
        last_contact=last_family_contact(session, request_id),
    )
    audit(
        session,
        user,
        "request.alternatives_viewed",
        "care_request",
        str(request_id),
        request,
        caregiver_ids=[str(a.caregiver_id) for a in found.alternatives],
    )
    session.commit()
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/{request_id}/diary")
def get_diary(
    request: Request,
    response: Response,
    request_id: uuid.UUID,
    user: StaffUser,
    session: DbSession,
) -> RequestDiaryOut:
    """What happened to the request, the internal notes and who follows it. Audited."""
    _reject_request_body(request)
    try:
        result = read_diary(session, request_id)
    except LookupError as exc:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, "Request not found") from exc
    audit(session, user, "request.diary_viewed", "care_request", str(request_id), request)
    session.commit()
    response.headers["Cache-Control"] = "no-store"
    return result


@router.post("/{request_id}/notes", status_code=204)
def write_note(
    request: Request, request_id: uuid.UUID, body: NoteIn, user: StaffUser, session: DbSession
) -> None:
    """For the colleagues: never sent to the family or to the LLM."""
    try:
        add_note(session, request_id, body.text.strip(), user, request)
    except LookupError as exc:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, "Request not found") from exc


@router.delete("/{request_id}/notes/{note_id}", status_code=204)
def remove_note(
    request: Request, request_id: uuid.UUID, note_id: uuid.UUID, user: StaffUser, session: DbSession
) -> None:
    """By its author or an admin."""
    try:
        delete_note(session, request_id, note_id, user, request)
    except LookupError as exc:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, "Note not found") from exc
    except NoteNotYoursError as exc:
        raise HTTPException(http_status.HTTP_403_FORBIDDEN, str(exc)) from exc


@router.put("/{request_id}/operator", status_code=204)
def assign_operator(
    request: Request, request_id: uuid.UUID, body: AssignIn, user: StaffUser, session: DbSession
) -> None:
    """Give the request to an active colleague, or take it. Audited."""
    try:
        assign(session, request_id, body.operator_id, user, request)
    except LookupError as exc:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, "Request not found") from exc
    except DiaryConflictError as exc:
        raise HTTPException(http_status.HTTP_409_CONFLICT, str(exc)) from exc


@router.get("/{request_id}/why-not/{caregiver_id}")
def get_why_not(
    request: Request,
    response: Response,
    request_id: uuid.UUID,
    caregiver_id: uuid.UUID,
    user: StaffUser,
    session: DbSession,
) -> WhyNotOut:
    """Why this caregiver is not among the proposed ones: each requirement, asked and offered.

    Computed by code, no LLM. Shows health-related data (needed skills): writes an audit entry.
    """
    _reject_request_body(request)
    try:
        result = why_not(session, request_id, caregiver_id)
    except LookupError as exc:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, "Not found") from exc
    audit(
        session,
        user,
        "request.caregiver_compared",
        "care_request",
        str(request_id),
        request,
        caregiver_id=str(caregiver_id),
    )
    session.commit()
    response.headers["Cache-Control"] = "no-store"
    return result


@router.post("/{request_id}/family-contact")
def record_family_contact(
    request: Request,
    response: Response,
    request_id: uuid.UUID,
    body: FamilyContactIn,
    user: StaffUser,
    session: DbSession,
) -> FamilyContactOut:
    """Email the family about changing the request; `phone` just records that they were called."""
    try:
        result = contact_family(session, request_id, body, user, request)
    except LookupError as exc:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, "Request not found") from exc
    except RequestConflictError as exc:
        raise HTTPException(http_status.HTTP_409_CONFLICT, str(exc)) from exc
    except FamilyRequestValidationError as exc:
        raise HTTPException(http_status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    except FamilyContactMailError as exc:
        raise HTTPException(http_status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    response.headers["Cache-Control"] = "no-store"
    return result


@router.put("/{request_id}/terms")
def update_terms(
    request: Request,
    response: Response,
    request_id: uuid.UUID,
    body: CareRequestTermsIn,
    user: StaffUser,
    session: DbSession,
) -> CareRequestSummary:
    """Apply the changes agreed with the family. The request goes back to in_review."""
    try:
        amend_request(session, request_id, body, user, request)
    except LookupError as exc:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, "Request not found") from exc
    except RequestConflictError as exc:
        raise HTTPException(http_status.HTTP_409_CONFLICT, str(exc)) from exc
    except FamilyRequestValidationError as exc:
        raise HTTPException(http_status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    row = session.execute(_REQUEST_SUMMARY.where(CareRequest.id == request_id)).mappings().one()
    response.headers["Cache-Control"] = "no-store"
    return CareRequestSummary.model_validate(row)


@router.post("/{request_id}/close")
def close(
    request: Request,
    response: Response,
    request_id: uuid.UUID,
    body: CloseRequestIn,
    user: StaffUser,
    session: DbSession,
) -> CareRequestSummary:
    """`cancelled` before a proposal exists, `closed` after. A running match answers 409."""
    try:
        close_request(session, request_id, body.reason, user, request)
    except LookupError as exc:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, "Request not found") from exc
    except RequestConflictError as exc:
        raise HTTPException(http_status.HTTP_409_CONFLICT, str(exc)) from exc
    row = session.execute(_REQUEST_SUMMARY.where(CareRequest.id == request_id)).mappings().one()
    response.headers["Cache-Control"] = "no-store"
    return CareRequestSummary.model_validate(row)

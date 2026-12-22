"""Family care-request creation, validation and magic-link email."""

import ipaddress
import uuid
from datetime import UTC, date, datetime
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.addresses import address_columns
from app.config import get_settings
from app.families.callbacks import forget_phone
from app.families.tokens import create_family_token
from app.geocoding import is_near_municipality
from app.mail import send_email
from app.models import AuditLog, CareRecipient, CareRequest, Municipality, Requester
from app.models.enums import AvailabilityType, RequestStatus
from app.notices import Notice, tell_staff
from app.schemas.common import Period, Schedule
from app.schemas.requests import CareRequestIn, FamilyRequestView

OPEN_REQUEST_STATUSES = (
    RequestStatus.SUBMITTED,
    RequestStatus.IN_REVIEW,
    RequestStatus.MATCHING,
    RequestStatus.PROPOSED,
    RequestStatus.OUTCOME_SENT,
    RequestStatus.PLACED,
)


# Same Italian strings as web/src/lib/labels.ts (requestStatusLabel).
REQUEST_STATUS_LABELS_IT: dict[RequestStatus, str] = {
    RequestStatus.SUBMITTED: "Ricevuta",
    RequestStatus.IN_REVIEW: "In lavorazione",
    RequestStatus.MATCHING: "Ricerca in corso",
    RequestStatus.PROPOSED: "Proposta pronta",
    RequestStatus.OUTCOME_SENT: "Proposta inviata",
    RequestStatus.PLACED: "Badante trovata",
    RequestStatus.CLOSED: "Chiusa",
    RequestStatus.CANCELLED: "Annullata",
}


def family_request_view(care_request: CareRequest) -> FamilyRequestView:
    """What the family sees: the status and its Italian label, nothing else."""
    return FamilyRequestView(
        id=care_request.id,
        status=care_request.status,
        status_label_it=REQUEST_STATUS_LABELS_IT[care_request.status],
        updated_at=care_request.updated_at,
    )


class FamilyRequestValidationError(ValueError):
    """A family form rule failed; the router maps this to HTTP 422."""


def request_from_form(form: CareRequestIn, now: datetime) -> CareRequest:
    """Map a validated family form to ORM objects (also used by synthetic loading)."""
    requester = Requester(
        first_name=form.requester.first_name,
        last_name=form.requester.last_name,
        email=str(form.requester.email),
        phone=form.requester.phone,
        relationship_to_recipient=form.requester.relationship_to_recipient,
        prefers_phone_call=form.requester.prefers_phone_call,
    )
    recipient_in = form.care_recipient
    recipient = CareRecipient(
        requester=requester,
        first_name=recipient_in.first_name,
        birth_year=recipient_in.birth_year,
        municipality_code=recipient_in.municipality_code,
        **address_columns(recipient_in.address),
        functional_needs=list(recipient_in.functional_needs),
        languages=recipient_in.languages,
        diet=list(recipient_in.diet),
        cooking_habits=recipient_in.cooking_habits,
        religious_practices_to_respect=recipient_in.religious_practices_to_respect,
        pets_at_home=recipient_in.pets_at_home,
        smoking_ok=recipient_in.smoking_ok,
    )
    return CareRequest(
        requester=requester,
        care_recipient=recipient,
        status=RequestStatus.SUBMITTED,
        care_type=form.care_type,
        weekdays=form.schedule.weekdays,
        start_time=form.schedule.start_time,
        end_time=form.schedule.end_time,
        start_date=form.period.start,
        end_date=form.period.end,
        private_room_available=form.private_room_available,
        needs_driver=form.needs_driver,
        intimate_care_gender_preference=form.intimate_care_gender_preference,
        free_text=form.free_text,
        consent_declared_at=now,
        created_at=now,
        updated_at=now,
    )


def validate_family_request(session: Session, form: CareRequestIn, *, today: date) -> None:
    """Apply the C1 form rules that need more than schema validation."""
    if not form.consent_health_data:
        raise FamilyRequestValidationError("consent_health_data must be true")
    if session.get(Municipality, form.care_recipient.municipality_code) is None:
        raise FamilyRequestValidationError("municipality_code does not exist")
    address = form.care_recipient.address
    if address and not is_near_municipality(
        form.care_recipient.municipality_code, address.lat, address.lon
    ):
        raise FamilyRequestValidationError("address is not in the municipality")

    validate_care_terms(
        form.care_type, form.schedule, form.period, form.private_room_available, today=today
    )


def validate_care_terms(
    care_type: AvailabilityType,
    schedule: Schedule,
    period: Period,
    private_room_available: bool | None,
    *,
    today: date | None,
) -> None:
    """Rules on type, hours and dates, shared by the form and by the operator's edits.

    `today=None` accepts a start in the past (an edit that leaves the start as it was).
    """
    is_live_in = care_type is AvailabilityType.LIVE_IN
    if is_live_in and schedule.end_time is not None:
        raise FamilyRequestValidationError("end_time must be empty for live-in care")
    if not is_live_in and schedule.end_time is None:
        raise FamilyRequestValidationError("end_time is required unless care is live-in")
    if not is_live_in:
        # Without a start the matching would read the request as "any hour".
        if schedule.start_time is None:
            raise FamilyRequestValidationError("start_time is required unless care is live-in")
        if schedule.start_time == schedule.end_time:
            raise FamilyRequestValidationError("start_time and end_time must differ")
    if is_live_in and private_room_available is None:
        raise FamilyRequestValidationError("private_room_available is required for live-in care")
    if today is not None and period.start < today:
        raise FamilyRequestValidationError("period.start must be today or later")
    if period.end is not None and period.end < period.start:
        raise FamilyRequestValidationError("period end must not be before period start")


def _audit_ip(client_ip: str | None) -> str | None:
    if client_ip is None:
        return None
    try:
        return str(ipaddress.ip_address(client_ip))
    except ValueError:
        return None


def create_family_request(
    session: Session,
    form: CareRequestIn,
    *,
    client_ip: str | None,
    now: datetime | None = None,
) -> CareRequest:
    """Validate, save and audit a family request, then commit it."""
    submitted_at = now or datetime.now(UTC)
    validate_family_request(
        session, form, today=submitted_at.astimezone(ZoneInfo("Europe/Rome")).date()
    )
    care_request = request_from_form(form, submitted_at)
    session.add(care_request)
    forget_phone(session, form.requester.phone)
    session.flush()
    session.add(
        AuditLog(
            actor_user_id=None,
            actor_kind="family",
            action="request.submitted",
            entity_type="care_request",
            entity_id=str(care_request.id),
            ip=_audit_ip(client_ip),
            details={"status": RequestStatus.SUBMITTED.value},
        )
    )
    tell_staff(session, care_request.id, Notice.NEW_REQUEST)
    session.commit()
    session.refresh(care_request)
    return care_request


def latest_open_request_for_email(session: Session, email: str) -> CareRequest | None:
    """Return the newest open request for an email, matched case-insensitively."""
    statement = (
        select(CareRequest)
        .join(Requester, CareRequest.requester_id == Requester.id)
        .where(
            func.lower(Requester.email) == email.lower(),
            CareRequest.status.in_(OPEN_REQUEST_STATUSES),
        )
        .order_by(CareRequest.created_at.desc(), CareRequest.id.desc())
        .limit(1)
    )
    return session.scalars(statement).first()


def magic_link_url(request_id: uuid.UUID) -> str:
    """Build the family status-page URL carrying a fresh signed token."""
    base_url = get_settings().web_base_url.rstrip("/")
    query = urlencode({"token": create_family_token(request_id)})
    return f"{base_url}/richiesta/stato?{query}"


def send_magic_link_email(email: str, request_id: uuid.UUID) -> None:
    """Send the Italian plain-text magic-link email, with no health data in it."""
    link = magic_link_url(request_id)
    body = (
        "Ciao,\n\n"
        "abbiamo ricevuto la tua richiesta su prontoBadante.\n"
        "Puoi seguirne lo stato da questo link personale:\n\n"
        f"{link}\n\n"
        "Il link è valido per 7 giorni e non richiede una password. "
        "Non condividerlo con altre persone.\n\n"
        "Se non hai inviato tu la richiesta, ignora questa email.\n"
    )
    send_email(email, "Il tuo link personale prontoBadante", body)

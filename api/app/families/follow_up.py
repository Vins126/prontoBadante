"""Operator and family after a search with no result: contact them, then edit the request.

Audit rows hold ids, enum values and names of changed fields: never the message or values.
"""

import logging
import uuid
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.audit import audit
from app.config import get_settings
from app.families.service import FamilyRequestValidationError, validate_care_terms
from app.mail import MailError, send_email
from app.matching.caregiver_ask import forget_confirmations
from app.models import AuditLog, CareRequest, User
from app.models.enums import AvailabilityType, ContactChannel, RequestStatus
from app.schemas.requests import CareRequestTermsIn, FamilyContactIn, FamilyContactOut

log = logging.getLogger(__name__)

CONTACT_ACTION = "request.family_contacted"
CONTACT_EMAIL_SUBJECT = "prontoBadante — Alternative per la tua richiesta"

# After the consent call and before a proposal is sent.
OPEN_FOR_CHANGES = (RequestStatus.IN_REVIEW, RequestStatus.PROPOSED)


class RequestConflictError(ValueError):
    """The request is not in a state that allows this step (HTTP 409)."""


class FamilyContactMailError(RuntimeError):
    """The email could not be delivered (HTTP 503)."""


def _lock_open_request(session: Session, request_id: uuid.UUID) -> CareRequest:
    care_request = session.scalar(
        select(CareRequest)
        .where(CareRequest.id == request_id)
        .options(joinedload(CareRequest.requester), joinedload(CareRequest.care_recipient))
        .with_for_update(of=CareRequest)
    )
    if care_request is None:
        raise LookupError(f"care request {request_id} not found")
    if care_request.status not in OPEN_FOR_CHANGES:
        raise RequestConflictError(
            f"request is {care_request.status.value}: this step needs in_review or proposed"
        )
    return care_request


def render_contact_email(*, requester_first_name: str, message: str) -> str:
    """Greeting and signature around the operator's text; no other data can leak here."""
    contact = (
        "Puoi rispondere a questa email oppure contattare il nostro servizio."
        if get_settings().mail_reply_to
        else "Per risponderci, contatta il nostro servizio."
    )
    return (
        f"Gentile {requester_first_name.strip() or 'famiglia'},\n\n{message}\n\n{contact}\n\n"
        "Un cordiale saluto,\nIl team di prontoBadante\n"
    )


def contact_family(
    session: Session,
    request_id: uuid.UUID,
    body: FamilyContactIn,
    actor: User,
    request: Request | None = None,
) -> FamilyContactOut:
    message = (body.message_it or "").strip()
    if body.channel is ContactChannel.EMAIL and not message:
        raise FamilyRequestValidationError("message_it is required for email")
    care_request = _lock_open_request(session, request_id)
    if body.channel is ContactChannel.EMAIL:
        text = render_contact_email(
            requester_first_name=care_request.requester.first_name, message=message
        )
        try:
            send_email(care_request.requester.email, CONTACT_EMAIL_SUBJECT, text)
        except MailError as exc:
            session.rollback()
            log.warning("contact email failed for request %s: %s", request_id, exc)
            raise FamilyContactMailError(
                "Unable to send the email, please try again later"
            ) from None
    audit(
        session,
        actor,
        CONTACT_ACTION,
        "care_request",
        str(request_id),
        request,
        channel=body.channel.value,
    )
    session.commit()
    return FamilyContactOut(channel=body.channel, contacted_at=datetime.now(UTC))


def last_family_contact(session: Session, request_id: uuid.UUID) -> FamilyContactOut | None:
    row = session.scalar(
        select(AuditLog)
        .where(
            AuditLog.entity_type == "care_request",
            AuditLog.entity_id == str(request_id),
            AuditLog.action == CONTACT_ACTION,
        )
        .order_by(AuditLog.id.desc())
        .limit(1)
    )
    if row is None or row.details is None:
        return None
    return FamilyContactOut(
        channel=ContactChannel(str(row.details["channel"])), contacted_at=row.at
    )


def amend_request(
    session: Session,
    request_id: uuid.UUID,
    body: CareRequestTermsIn,
    actor: User,
    request: Request | None = None,
) -> CareRequest:
    """Replace the editable terms. A proposal not sent yet refers to the old ones, so the
    request returns to in_review, where the state machine refuses to decide on it."""
    care_request = _lock_open_request(session, request_id)
    recipient = care_request.care_recipient
    start_changed = body.period.start != care_request.start_date
    validate_care_terms(
        body.care_type,
        body.schedule,
        body.period,
        body.private_room_available,
        today=datetime.now(ZoneInfo("Europe/Rome")).date() if start_changed else None,
    )
    live_in = body.care_type is AvailabilityType.LIVE_IN
    request_values = {
        "care_type": body.care_type,
        "weekdays": sorted(body.schedule.weekdays),
        "start_time": body.schedule.start_time,
        "end_time": body.schedule.end_time,
        "start_date": body.period.start,
        "end_date": body.period.end,
        "private_room_available": body.private_room_available if live_in else None,
        "needs_driver": body.needs_driver,
    }
    recipient_values = {"pets_at_home": body.pets_at_home, "smoking_ok": body.smoking_ok}
    changed = []
    for target, values in ((care_request, request_values), (recipient, recipient_values)):
        for name, value in values.items():
            old = getattr(target, name)
            if (sorted(old) if name == "weekdays" else old) != value:
                setattr(target, name, value)
                changed.append(name)
    if changed:
        previous = care_request.status
        care_request.status = RequestStatus.IN_REVIEW
        forget_confirmations(session, care_request.id)
        audit(
            session,
            actor,
            "request.amended",
            "care_request",
            str(request_id),
            request,
            changed_fields=changed,
            from_status=previous.value,
            to_status=care_request.status.value,
        )
    session.commit()
    return care_request

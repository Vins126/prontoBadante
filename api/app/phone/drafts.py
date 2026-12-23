"""What a call leaves: a draft for an operator, or only a name and a phone to call back.

A draft lives until the first of these: an operator turned it into a request or threw it away, or
`RETENTION` has passed. Nothing here starts a search.
"""

import uuid
from datetime import UTC, datetime

from fastapi import Request
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.audit import audit
from app.families.callbacks import RETENTION, canonical_phone
from app.families.service import create_family_request
from app.models import AuditLog, CallbackRequest, CareRequest, Municipality, PhoneDraft, User
from app.phone.questionnaire import Call, Outcome
from app.schemas.phone import PhoneAnswers, PhoneDraftOut, PhoneDraftSummary
from app.schemas.requests import CareRequestIn

UNKNOWN_NAME = "Chi ha telefonato"
_MAX_LISTED = 200


class DraftNotFoundError(Exception):
    """Already handled by a colleague, or expired."""


def keep(session: Session, call: Call) -> Outcome:
    """Saves the result of a call, also of one that dropped. Commits."""
    outcome = call.outcome
    if outcome is Outcome.NOTHING or call.phone is None:
        return Outcome.NOTHING
    if outcome is Outcome.DRAFT:
        # Whoever calls twice is one person to call: the last answers count.
        session.execute(delete(PhoneDraft).where(PhoneDraft.phone == call.phone))
        session.execute(delete(CallbackRequest).where(CallbackRequest.phone == call.phone))
        draft = PhoneDraft(
            phone=call.phone,
            answers=call.answers.model_dump(mode="json", exclude_defaults=True),
            created_at=datetime.now(UTC),
        )
        session.add(draft)
        session.flush()
        action, entity, entity_id = "phone_draft.left", "phone_draft", draft.id
    else:
        created = session.scalar(
            insert(CallbackRequest)
            .values(id=uuid.uuid4(), first_name=call.first_name or UNKNOWN_NAME, phone=call.phone)
            .on_conflict_do_nothing(index_elements=[CallbackRequest.phone])
            .returning(CallbackRequest.id)
        )
        if created is None:
            session.commit()
            return outcome
        action, entity, entity_id = "callback.requested", "callback_request", created
    session.add(
        AuditLog(actor_kind="family", action=action, entity_type=entity, entity_id=str(entity_id))
    )
    session.commit()
    return outcome


def forget_expired(session: Session) -> int:
    """Called every night and whenever the list is used. The caller commits."""
    limit = datetime.now(UTC) - RETENTION
    gone = session.scalars(
        delete(PhoneDraft).where(PhoneDraft.created_at < limit).returning(PhoneDraft.id)
    ).all()
    return len(gone)


def list_drafts(session: Session, user: User, request: Request) -> list[PhoneDraftSummary]:
    """Who to call, oldest first. No answers: they are read one draft at a time."""
    forget_expired(session)
    rows = session.scalars(
        select(PhoneDraft).order_by(PhoneDraft.created_at, PhoneDraft.id).limit(_MAX_LISTED)
    )
    result = [_summary(row) for row in rows]
    if result:
        ids = [str(item.id) for item in result]
        audit(session, user, "phone_draft.listed", "phone_draft", None, request, ids=ids)
    session.commit()
    return result


def view_draft(
    session: Session, draft_id: uuid.UUID, user: User, request: Request
) -> PhoneDraftOut:
    forget_expired(session)
    draft = session.get(PhoneDraft, draft_id)
    if draft is None:
        session.commit()
        raise DraftNotFoundError("phone draft not found")
    answers = PhoneAnswers.model_validate(draft.answers)
    place = session.get(Municipality, answers.municipality_code or "")
    result = PhoneDraftOut(
        **_summary(draft).model_dump(),
        answers=answers,
        municipality_name=place.name if place else None,
        municipality_province=place.province if place else None,
        consent_declared_at=draft.created_at,
    )
    audit(session, user, "phone_draft.viewed", "phone_draft", str(draft_id), request)
    session.commit()
    return result


def discard_draft(session: Session, draft_id: uuid.UUID, user: User, request: Request) -> None:
    _take(session, draft_id)
    audit(session, user, "phone_draft.discarded", "phone_draft", str(draft_id), request)
    session.commit()


def request_from_draft(
    session: Session, draft_id: uuid.UUID, form: CareRequestIn, user: User, request: Request
) -> CareRequest:
    """The operator called and completed the answers. One transaction: the draft goes, the request
    stays; a form refused by the rules leaves the draft where it was (the caller rolls back)."""
    _take(session, draft_id)
    audit(session, user, "phone_draft.completed", "phone_draft", str(draft_id), request)
    return create_family_request(session, form, client_ip=None)


def _take(session: Session, draft_id: uuid.UUID) -> None:
    found = session.scalar(
        delete(PhoneDraft).where(PhoneDraft.id == draft_id).returning(PhoneDraft.id)
    )
    if found is None:
        raise DraftNotFoundError("phone draft not found")


def _summary(draft: PhoneDraft) -> PhoneDraftSummary:
    return PhoneDraftSummary(
        id=draft.id,
        first_name=draft.answers.get("requester_first_name"),
        phone=draft.phone,
        created_at=draft.created_at,
    )


def drafts_of(session: Session, phone: str | None) -> list[PhoneDraft]:
    """For the copy and the erasure of a person's data."""
    if not phone:
        return []
    return list(
        session.scalars(select(PhoneDraft).where(PhoneDraft.phone == canonical_phone(phone)))
    )

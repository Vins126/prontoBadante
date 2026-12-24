"""What happened to a request, in order, with the operators' notes (#107).

The events are the rows of the access log about the request and its proposals: written once, with
the action itself. Only the ones that move the request on; who opened which page stays in the log.
Notes are internal: no page of the family, no email and no prompt reads them.
"""

import uuid

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import audit
from app.models import AuditLog, Caregiver, CareRequest, Match, RequestNote, User
from app.models.enums import Role
from app.schemas.requests import DiaryEntry, OperatorOut, RequestDiaryOut

NOTE_ACTION = "request.note_added"
ASSIGN_ACTION = "request.assigned"

# The detail that says how it went, for the events that have one.
_VALUE = {
    "request.submitted": None,
    "request.consent_confirmed": None,
    "request.amended": None,
    "request.family_contacted": "channel",
    "request.replacement_started": "type",
    "request.created_as_replacement": "type",
    "request.cancelled": "reason",
    "request.closed": "reason",
    ASSIGN_ACTION: None,
    "match.decided": None,
    "match.choice_undone": None,
    "match.caregiver_asked": None,
    "match.caregiver_answered": "available",
    "match.sent": "channel",
    "match.family_accepted": None,
    "match.outcome_recorded": "outcome",
    "match.follow_up_recorded": "follow_up_status",
}


class DiaryConflictError(ValueError):
    """Not allowed now (HTTP 409)."""


class NoteNotYoursError(ValueError):
    """Only who wrote a note, or an admin, can delete it (HTTP 403)."""


def _operators(session: Session) -> list[User]:
    return list(
        session.scalars(
            select(User)
            .where(User.role.in_([Role.OPERATOR, Role.ADMIN]), User.is_active)
            .order_by(User.full_name, User.id)
        )
    )


def _name_ids(details: dict[str, object] | None, key: str) -> uuid.UUID | None:
    value = (details or {}).get(key)
    return uuid.UUID(str(value)) if value else None


def read_diary(session: Session, request_id: uuid.UUID) -> RequestDiaryOut:
    care_request = session.get(CareRequest, request_id)
    if care_request is None:
        raise LookupError(f"care request {request_id} not found")
    matches = session.scalars(select(Match.id).where(Match.request_id == request_id))
    about = [str(request_id), *(str(m) for m in matches)]
    events = session.scalars(
        select(AuditLog)
        .where(AuditLog.entity_id.in_(about), AuditLog.action.in_(_VALUE))
        .order_by(AuditLog.id)
    ).all()
    notes = session.scalars(select(RequestNote).where(RequestNote.request_id == request_id)).all()

    wanted = {e.actor_user_id for e in events} | {n.author_id for n in notes}
    wanted |= {_name_ids(e.details, "assigned_to") for e in events}
    users = {
        u.id: u.full_name for u in session.scalars(select(User).where(User.id.in_(wanted - {None})))
    }
    chosen = {_name_ids(e.details, "caregiver_id") for e in events} - {None}
    caregivers = {
        c.id: f"{c.first_name} {c.last_name}"
        for c in session.scalars(select(Caregiver).where(Caregiver.id.in_(chosen)))
    }

    def value(event: AuditLog) -> str | None:
        key = _VALUE[event.action]
        found = (event.details or {}).get(key) if key else None
        if isinstance(found, bool):
            return "yes" if found else "no"
        return None if found is None else str(found)

    entries = [
        DiaryEntry(
            at=e.at,
            action=e.action,
            actor_kind=e.actor_kind,
            actor_name=users.get(e.actor_user_id) if e.actor_user_id else None,
            value=value(e),
            person=caregivers.get(_name_ids(e.details, "caregiver_id") or uuid.UUID(int=0))
            or users.get(_name_ids(e.details, "assigned_to") or uuid.UUID(int=0)),
        )
        for e in events
    ]
    entries += [
        DiaryEntry(
            at=n.created_at,
            action=NOTE_ACTION,
            actor_kind="user",
            actor_name=users.get(n.author_id) if n.author_id else None,
            note_id=n.id,
            text=n.text,
            author_id=n.author_id,
        )
        for n in notes
    ]
    entries.sort(key=lambda entry: entry.at)
    return RequestDiaryOut(
        assigned_operator_id=care_request.assigned_operator_id,
        operators=[OperatorOut(id=u.id, full_name=u.full_name) for u in _operators(session)],
        entries=entries,
    )


def add_note(
    session: Session, request_id: uuid.UUID, text: str, actor: User, request: Request | None = None
) -> None:
    if session.get(CareRequest, request_id) is None:
        raise LookupError(f"care request {request_id} not found")
    note = RequestNote(request_id=request_id, author_id=actor.id, text=text)
    session.add(note)
    session.flush()
    audit(
        session,
        actor,
        NOTE_ACTION,
        "care_request",
        str(request_id),
        request,
        note_id=str(note.id),
    )
    session.commit()


def delete_note(
    session: Session,
    request_id: uuid.UUID,
    note_id: uuid.UUID,
    actor: User,
    request: Request | None = None,
) -> None:
    """For a note written on the wrong request, or with something that should not be there."""
    note = session.get(RequestNote, note_id)
    if note is None or note.request_id != request_id:
        raise LookupError(f"note {note_id} not found")
    if note.author_id != actor.id and actor.role is not Role.ADMIN:
        raise NoteNotYoursError("only the author or an admin can delete a note")
    session.delete(note)
    audit(
        session,
        actor,
        "request.note_deleted",
        "care_request",
        str(request_id),
        request,
        note_id=str(note_id),
    )
    session.commit()


def assign(
    session: Session,
    request_id: uuid.UUID,
    operator_id: uuid.UUID,
    actor: User,
    request: Request | None = None,
) -> None:
    """Give the request to an active colleague, or take it."""
    care_request = session.get(CareRequest, request_id, with_for_update=True)
    if care_request is None:
        raise LookupError(f"care request {request_id} not found")
    if operator_id not in {u.id for u in _operators(session)}:
        raise DiaryConflictError("the new operator has no active staff account")
    before = care_request.assigned_operator_id
    if before == operator_id:
        session.rollback()
        return
    care_request.assigned_operator_id = operator_id
    audit(
        session,
        actor,
        ASSIGN_ACTION,
        "care_request",
        str(request_id),
        request,
        assigned_from=str(before) if before else None,
        assigned_to=str(operator_id),
    )
    session.commit()

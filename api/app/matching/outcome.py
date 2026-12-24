"""E3: operator decision, proposal send, family outcome and 30-day follow-up.

Every transition enforces `docs/diagrams/states.md` under row locks in a strict
lock order (`CareRequest` -> `Match` -> `Caregiver`) to prevent races and
deadlocks. Every step writes an `audit_logs` entry containing only IDs and
enum values (never free text, contact data or health data).
"""

import logging
import uuid
from datetime import UTC, datetime

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.audit import audit, audit_family
from app.config import get_settings
from app.families.service import magic_link_url
from app.mail import MailError, send_email
from app.matching.caregiver_ask import clear_ask, ensure_not_reserved
from app.matching.commitments import ensure_free, update_status
from app.matching.declined import OUTCOME_ACTION, declined_caregivers
from app.matching.outcome_errors import (
    MatchMailDeliveryError,
    MatchNotFoundError,
    MatchOutcomeValidationError,
    MatchTransitionConflictError,
)
from app.models import Availability, Caregiver, CareRequest, Match, MatchCandidate, User
from app.models.enums import (
    AvailabilityType,
    CaregiverStatus,
    ContactChannel,
    FollowUpStatus,
    MatchOutcome,
    MatchStatus,
    RequestStatus,
)
from app.schemas.matching import DecisionIn, FollowUpIn, OutcomeIn, SendIn

log = logging.getLogger(__name__)

MAX_NOTE_LENGTH = 2000
MAX_MESSAGE_LENGTH = 4000

PROPOSAL_EMAIL_SUBJECT = "prontoBadante — Proposta di assistenza per la tua richiesta"

AVAILABILITY_TYPE_IT: dict[AvailabilityType, str] = {
    AvailabilityType.LIVE_IN: "Convivenza",
    AvailabilityType.DAY: "Assistenza diurna",
    AvailabilityType.NIGHT: "Assistenza notturna",
    AvailabilityType.HOURLY: "Assistenza a ore",
}

_WEEKDAY_SHORT_IT: dict[int, str] = {
    1: "Lun",
    2: "Mar",
    3: "Mer",
    4: "Gio",
    5: "Ven",
    6: "Sab",
    7: "Dom",
}


def _normalize_text(value: str | None, *, field_name: str, max_length: int) -> str | None:
    if value is None:
        return None
    if "\x00" in value:
        raise MatchOutcomeValidationError(f"{field_name} must not contain NUL characters")
    if len(value) > max_length:
        raise MatchOutcomeValidationError(f"{field_name} must be at most {max_length} characters")
    return value.strip() or None


def format_weekdays_it(weekdays: list[int]) -> str:
    days = sorted({d for d in weekdays if 1 <= d <= 7})
    if not days:
        return "giorni da concordare"
    if days == [1, 2, 3, 4, 5, 6, 7]:
        return "tutti i giorni (Lun-Dom)"
    if len(days) >= 3 and all(days[i] == days[i - 1] + 1 for i in range(1, len(days))):
        return f"{_WEEKDAY_SHORT_IT[days[0]]}-{_WEEKDAY_SHORT_IT[days[-1]]}"
    return ", ".join(_WEEKDAY_SHORT_IT[d] for d in days)


def _format_availability_it(item: Availability) -> str:
    parts = [
        AVAILABILITY_TYPE_IT[item.type],
        format_weekdays_it(list(item.weekdays)),
    ]
    if item.start_time is not None and item.end_time is not None:
        parts.append(f"{item.start_time.strftime('%H:%M')}-{item.end_time.strftime('%H:%M')}")
    period = f"dal {item.available_from.strftime('%d/%m/%Y')}"
    if item.available_until is not None:
        period = f"{period} al {item.available_until.strftime('%d/%m/%Y')}"
    parts.append(period)
    return " · ".join(parts)


def render_proposal_email(
    *,
    requester_first_name: str,
    caregiver_first_name: str,
    availabilities: list[Availability],
    operator_note: str | None,
    page_url: str,
) -> tuple[str, str]:
    """Render the Italian proposal email sent to the family.

    By design this function only accepts the requester's first name, the chosen
    caregiver's first name and availabilities, and the operator's note: no
    health data, no other candidates and no caregiver contacts can leak here.
    """
    greeting_name = requester_first_name.strip() or "famiglia"
    proposed_name = caregiver_first_name.strip()

    ordered_availabilities = sorted(
        availabilities,
        key=lambda a: (
            a.available_from,
            a.type.value,
            tuple(sorted(a.weekdays)),
            a.start_time.isoformat() if a.start_time is not None else "",
        ),
    )
    if ordered_availabilities:
        availability_lines = [f"- {_format_availability_it(a)}" for a in ordered_availabilities]
    else:
        availability_lines = ["- Da concordare con l'operatore"]

    paragraphs = [
        f"Gentile {greeting_name},",
        "abbiamo selezionato una proposta di assistenza per la tua richiesta su prontoBadante.",
        f"Badante proposta: {proposed_name}",
        "Disponibilità indicata:\n" + "\n".join(availability_lines),
    ]
    if operator_note:
        paragraphs.append(f"Note dell'operatore:\n{operator_note}")
    paragraphs.append(
        "Per rispondere apri la tua pagina personale: ti manderemo un codice per email, poi potrai "
        f"accettare o chiedere un'altra proposta.\n{page_url}\n"
        "Il link è valido per 7 giorni. Non condividerlo con altre persone."
    )
    # Replies reach someone only when a Reply-To mailbox is configured.
    contact = (
        "rispondi a questa email oppure contatta il nostro servizio."
        if get_settings().mail_reply_to
        else "contatta il nostro servizio."
    )
    paragraphs.append(f"Preferisci parlare con noi o vuoi altre informazioni? Allora {contact}")
    paragraphs.append("Un cordiale saluto,\nIl team di prontoBadante")
    return PROPOSAL_EMAIL_SUBJECT, "\n\n".join(paragraphs) + "\n"


def _lock_request_and_match(
    session: Session,
    match_id: uuid.UUID,
    *,
    load_requester: bool = False,
) -> tuple[CareRequest, Match]:
    """Acquire locks in strict order CareRequest -> Match."""
    request_id = session.scalar(select(Match.request_id).where(Match.id == match_id))
    if request_id is None:
        raise MatchNotFoundError("Match not found")

    request_stmt = select(CareRequest).where(CareRequest.id == request_id).with_for_update()
    if load_requester:
        request_stmt = request_stmt.options(selectinload(CareRequest.requester))
    care_request = session.scalar(request_stmt)
    if care_request is None:
        raise MatchNotFoundError("Request not found")

    match = session.scalar(
        select(Match)
        .where(Match.id == match_id)
        .options(selectinload(Match.candidates))
        .with_for_update()
    )
    if match is None:
        raise MatchNotFoundError("Match not found")
    return care_request, match


def _find_candidate(match: Match, candidate_id: uuid.UUID) -> MatchCandidate | None:
    for candidate in match.candidates:
        if candidate.id == candidate_id:
            return candidate
    return None


def _lock_caregiver(
    session: Session,
    caregiver_id: uuid.UUID,
    *,
    load_availabilities: bool = False,
) -> Caregiver:
    stmt = select(Caregiver).where(Caregiver.id == caregiver_id).with_for_update()
    if load_availabilities:
        stmt = stmt.options(selectinload(Caregiver.availabilities))
    caregiver = session.scalar(stmt)
    if caregiver is None:
        raise MatchNotFoundError("Caregiver not found")
    return caregiver


def decide_match(
    session: Session,
    match_id: uuid.UUID,
    body: DecisionIn,
    actor: User,
    request: Request | None = None,
) -> Match:
    """Operator selects one candidate from a completed, undecided match."""
    note = _normalize_text(body.note, field_name="note", max_length=MAX_NOTE_LENGTH)
    care_request, match = _lock_request_and_match(session, match_id)

    if match.status is not MatchStatus.COMPLETED:
        raise MatchTransitionConflictError(
            f"cannot decide on match in status {match.status.value}: match must be completed"
        )
    # After a "declined" the operator picks another of the three (states.md:
    # outcome_sent -> proposed); otherwise there is one decision per match.
    redecide = match.outcome is MatchOutcome.DECLINED
    if not redecide and (
        match.selected_candidate_id is not None
        or match.sent_at is not None
        or match.outcome is not None
        or match.follow_up_status is not None
    ):
        raise MatchTransitionConflictError("match decision has already been recorded")
    if care_request.status is not RequestStatus.PROPOSED:
        raise MatchTransitionConflictError(
            f"cannot decide on match when request is {care_request.status.value}"
        )

    candidate = _find_candidate(match, body.candidate_id)
    if candidate is None:
        raise MatchNotFoundError("Candidate not found in this match")
    if candidate.caregiver_id in declined_caregivers(session, care_request.id):
        raise MatchTransitionConflictError("the family declined this caregiver: pick another")

    caregiver = _lock_caregiver(session, candidate.caregiver_id)
    if caregiver.status is not CaregiverStatus.ACTIVE:
        raise MatchTransitionConflictError(
            f"caregiver is {caregiver.status.value}: only active caregivers can be selected"
        )
    ensure_not_reserved(session, caregiver.id, care_request.id)
    ensure_free(session, caregiver.id, care_request)

    if redecide:
        match.sent_channel = None
        match.sent_at = None
        match.outcome = None
        match.outcome_at = None
        match.sent_note = None
        match.family_accepted_at = None
    clear_ask(match)
    match.selected_candidate_id = candidate.id
    match.operator_note = note
    match.decided_by = actor.id
    match.decided_at = datetime.now(UTC)

    audit(
        session,
        actor,
        "match.decided",
        "match",
        str(match.id),
        request,
        request_id=str(care_request.id),
        candidate_id=str(candidate.id),
        caregiver_id=str(caregiver.id),
    )
    session.commit()
    return match


def send_match_proposal(
    session: Session,
    match_id: uuid.UUID,
    body: SendIn,
    actor: User,
    request: Request | None = None,
) -> Match:
    """Send the decided proposal to the family (email or recorded phone/other call)."""
    custom_message = _normalize_text(
        body.message_it, field_name="message_it", max_length=MAX_MESSAGE_LENGTH
    )
    care_request, match = _lock_request_and_match(session, match_id, load_requester=True)

    if match.status is not MatchStatus.COMPLETED:
        raise MatchTransitionConflictError(
            f"cannot send proposal for match in status {match.status.value}"
        )
    if match.selected_candidate_id is None:
        raise MatchTransitionConflictError("match has no selected candidate")
    if match.sent_at is not None:
        raise MatchTransitionConflictError("match proposal has already been sent")
    if match.outcome is not None or match.follow_up_status is not None:
        raise MatchTransitionConflictError("match has already moved past sending")
    if care_request.status is not RequestStatus.PROPOSED:
        raise MatchTransitionConflictError(
            f"cannot send proposal when request is {care_request.status.value}"
        )

    candidate = _find_candidate(match, match.selected_candidate_id)
    if candidate is None:
        raise MatchNotFoundError("Selected candidate not found in this match")
    # Chosen here, then sent and declined through another run of the same request.
    if candidate.caregiver_id in declined_caregivers(session, care_request.id):
        raise MatchTransitionConflictError("the family declined this caregiver: pick another")

    caregiver = _lock_caregiver(
        session,
        candidate.caregiver_id,
        load_availabilities=body.channel is ContactChannel.EMAIL,
    )
    if caregiver.status is not CaregiverStatus.ACTIVE:
        raise MatchTransitionConflictError(
            f"caregiver is {caregiver.status.value}: only active caregivers can be proposed"
        )
    if match.caregiver_confirmed_at is None:
        raise MatchTransitionConflictError("the caregiver has not confirmed yet")
    ensure_not_reserved(session, caregiver.id, care_request.id)
    ensure_free(session, caregiver.id, care_request)

    if body.channel is ContactChannel.EMAIL:
        subject, body_text = render_proposal_email(
            requester_first_name=care_request.requester.first_name,
            caregiver_first_name=caregiver.first_name,
            availabilities=list(caregiver.availabilities),
            operator_note=custom_message if custom_message is not None else match.operator_note,
            page_url=magic_link_url(care_request.id),
        )
        try:
            send_email(care_request.requester.email, subject, body_text)
        except MailError as exc:
            session.rollback()
            log.warning("proposal email failed for match %s: %s", match.id, exc)
            raise MatchMailDeliveryError(
                "Unable to send proposal email, please try again later"
            ) from None

    previous_request_status = care_request.status
    match.sent_channel = body.channel
    match.sent_note = custom_message if custom_message is not None else match.operator_note
    match.sent_at = datetime.now(UTC)
    care_request.status = RequestStatus.OUTCOME_SENT

    audit(
        session,
        actor,
        "match.sent",
        "match",
        str(match.id),
        request,
        request_id=str(care_request.id),
        candidate_id=str(candidate.id),
        caregiver_id=str(caregiver.id),
        channel=body.channel.value,
        request_from_status=previous_request_status.value,
        request_to_status=care_request.status.value,
    )
    session.commit()
    return match


def record_match_outcome(
    session: Session,
    match_id: uuid.UUID,
    body: OutcomeIn,
    actor: User | None,
    request: Request | None = None,
) -> Match:
    """Record the family's answer (`accepted`, `declined`, `no_answer`).

    `actor=None`: the family itself declined from its page (`family_answer.py`).
    """
    note = _normalize_text(body.note, field_name="note", max_length=MAX_NOTE_LENGTH)
    care_request, match = _lock_request_and_match(session, match_id)

    if match.status is not MatchStatus.COMPLETED:
        raise MatchTransitionConflictError(
            f"cannot record outcome for match in status {match.status.value}"
        )
    if match.selected_candidate_id is None or match.sent_at is None:
        raise MatchTransitionConflictError("match proposal has not been sent yet")
    # "no_answer" keeps waiting: the family's later answer can still be recorded.
    if match.outcome is not None and match.outcome is not MatchOutcome.NO_ANSWER:
        raise MatchTransitionConflictError("match outcome has already been recorded")
    if care_request.status is not RequestStatus.OUTCOME_SENT:
        raise MatchTransitionConflictError(
            f"cannot record outcome when request is {care_request.status.value}"
        )

    candidate = _find_candidate(match, match.selected_candidate_id)
    if candidate is None:
        raise MatchNotFoundError("Selected candidate not found in this match")

    previous_request_status = care_request.status
    audit_details: dict[str, object] = {
        "request_id": str(care_request.id),
        "candidate_id": str(candidate.id),
        "caregiver_id": str(candidate.caregiver_id),
        "outcome": body.outcome.value,
        "request_from_status": previous_request_status.value,
    }

    if body.outcome is MatchOutcome.ACCEPTED:
        caregiver = _lock_caregiver(session, candidate.caregiver_id)
        if caregiver.status is not CaregiverStatus.ACTIVE:
            raise MatchTransitionConflictError(
                f"caregiver is {caregiver.status.value}: only active caregivers can be placed"
            )
        ensure_free(session, caregiver.id, care_request)
        previous_caregiver_status = caregiver.status
        care_request.status = RequestStatus.PLACED
        match.outcome = body.outcome
        update_status(session, caregiver)
        audit_details["caregiver_from_status"] = previous_caregiver_status.value
        audit_details["caregiver_to_status"] = caregiver.status.value
    elif body.outcome is MatchOutcome.DECLINED:
        care_request.status = RequestStatus.PROPOSED

    match.outcome = body.outcome
    match.outcome_at = datetime.now(UTC)
    match.outcome_note = note
    audit_details["request_to_status"] = care_request.status.value

    if actor is None:
        audit_family(session, OUTCOME_ACTION, "match", str(match.id), request, **audit_details)
    else:
        audit(session, actor, OUTCOME_ACTION, "match", str(match.id), request, **audit_details)
    session.commit()
    return match


def record_match_follow_up(
    session: Session,
    match_id: uuid.UUID,
    body: FollowUpIn,
    actor: User,
    request: Request | None = None,
) -> Match:
    """Record a follow-up check; `ended` frees the caregiver's hours.

    Only `ended` is final: after `going_well` or `issues` the placement goes on, and its end
    must still be recorded, or those hours would stay taken for good.
    """
    note = _normalize_text(body.note, field_name="note", max_length=MAX_NOTE_LENGTH)
    care_request, match = _lock_request_and_match(session, match_id)

    if match.status is not MatchStatus.COMPLETED:
        raise MatchTransitionConflictError(
            f"cannot record follow-up for match in status {match.status.value}"
        )
    if match.outcome is None:
        raise MatchTransitionConflictError("match outcome has not been recorded yet")
    if match.outcome is not MatchOutcome.ACCEPTED:
        raise MatchTransitionConflictError("follow-up is only allowed for accepted matches")
    if match.follow_up_status is FollowUpStatus.ENDED:
        raise MatchTransitionConflictError("the placement has already ended")
    if care_request.status is not RequestStatus.PLACED:
        raise MatchTransitionConflictError(
            f"cannot record follow-up when request is {care_request.status.value}"
        )
    if match.selected_candidate_id is None:
        raise MatchTransitionConflictError("match has no selected candidate")

    candidate = _find_candidate(match, match.selected_candidate_id)
    if candidate is None:
        raise MatchNotFoundError("Selected candidate not found in this match")

    audit_details: dict[str, object] = {
        "request_id": str(care_request.id),
        "candidate_id": str(candidate.id),
        "caregiver_id": str(candidate.caregiver_id),
        "follow_up_status": body.status.value,
    }

    if body.status is FollowUpStatus.ENDED:
        caregiver = _lock_caregiver(session, candidate.caregiver_id)
        previous_caregiver_status = caregiver.status
        previous_request_status = care_request.status
        care_request.status = RequestStatus.CLOSED
        update_status(session, caregiver)
        audit_details["caregiver_from_status"] = previous_caregiver_status.value
        audit_details["caregiver_to_status"] = caregiver.status.value
        audit_details["request_from_status"] = previous_request_status.value
        audit_details["request_to_status"] = care_request.status.value

    match.follow_up_status = body.status
    match.follow_up_at = datetime.now(UTC)
    match.follow_up_note = note

    audit(
        session,
        actor,
        "match.follow_up_recorded",
        "match",
        str(match.id),
        request,
        **audit_details,
    )
    session.commit()
    return match

"""The caregiver says yes or no before the family is contacted (#85).

She answers from an emailed link or on the phone, where the operator records it. The link is
signed, expires, and works for one answer only: `Match.ask_id` holds the open question, and a new
email, an answer or another choice replaces or clears it.

Lock order as in `outcome.py`: CareRequest -> Match -> Caregiver.
"""

import logging
import uuid
from datetime import UTC, datetime
from decimal import Decimal

from fastapi import Request
from sqlalchemy import select, update
from sqlalchemy.orm import Session, aliased

from app.audit import audit, request_ip
from app.config import get_settings
from app.families.tokens import ASK_LIFETIME, create_ask_token, verify_ask_token
from app.mail import MailError, send_email
from app.matching.outcome_errors import (
    MatchMailDeliveryError,
    MatchNotFoundError,
    MatchTransitionConflictError,
)
from app.models import (
    AuditLog,
    Caregiver,
    CareRequest,
    Match,
    MatchCandidate,
    Municipality,
    User,
)
from app.models.enums import (
    AvailabilityType,
    CaregiverStatus,
    FunctionalNeed,
    MatchOutcome,
    MatchStatus,
    RequestStatus,
    Skill,
)
from app.notices import Notice, tell_staff
from app.schemas.matching import CaregiverAskOut

log = logging.getLogger(__name__)

ANSWER_ACTION = "match.caregiver_answered"
RESERVED = "caregiver is already chosen for another request: pick another or wait for its answer"
ASK_EMAIL_SUBJECT = "prontoBadante: c'è una proposta di lavoro per te"

# What she is told about the care: the skills it takes, never the person's needs as written.
NEED_SKILLS: dict[FunctionalNeed, Skill] = {
    FunctionalNeed.PERSONAL_HYGIENE: Skill.PERSONAL_CARE,
    FunctionalNeed.DRESSING: Skill.PERSONAL_CARE,
    FunctionalNeed.TRANSFERS: Skill.MOBILITY,
    FunctionalNeed.WALKING_SUPPORT: Skill.MOBILITY,
    FunctionalNeed.FEEDING: Skill.NUTRITION,
    FunctionalNeed.COOKING: Skill.NUTRITION,
    FunctionalNeed.MEDICATION_REMINDERS: Skill.SUPERVISION,
    FunctionalNeed.NIGHT_SUPERVISION: Skill.SUPERVISION,
    FunctionalNeed.COGNITIVE_SUPPORT: Skill.DEMENTIA,
    FunctionalNeed.HOUSEHOLD: Skill.HOUSEHOLD,
    FunctionalNeed.SHOPPING_ERRANDS: Skill.ACCOMPANIMENT,
    FunctionalNeed.ACCOMPANIMENT: Skill.ACCOMPANIMENT,
    FunctionalNeed.COMPANIONSHIP: Skill.COMPANIONSHIP,
}


def clear_ask(match: Match) -> None:
    match.ask_id = None
    match.caregiver_asked_at = None
    match.caregiver_confirmed_at = None


def forget_confirmations(session: Session, request_id: uuid.UUID) -> None:
    """The request changed: a yes given to the old hours or days no longer counts."""
    session.execute(
        update(Match)
        .where(Match.request_id == request_id, Match.sent_at.is_(None))
        .values(ask_id=None, caregiver_asked_at=None, caregiver_confirmed_at=None)
    )


def ensure_not_reserved(
    session: Session, caregiver_id: uuid.UUID, request_id: uuid.UUID | None = None
) -> None:
    """One proposal at a time: refused when a request other than `request_id` has her.

    Call it with the caregiver row locked: the first operator wins.
    """
    later = aliased(Match)
    taken = session.scalar(
        select(Match.id)
        .join(MatchCandidate, MatchCandidate.id == Match.selected_candidate_id)
        .join(CareRequest, CareRequest.id == Match.request_id)
        .where(
            MatchCandidate.caregiver_id == caregiver_id,
            Match.request_id.is_distinct_from(request_id),
            CareRequest.status.in_([RequestStatus.PROPOSED, RequestStatus.OUTCOME_SENT]),
            Match.outcome.is_distinct_from(MatchOutcome.DECLINED),
            # A choice in an older run, replaced by the choice in a newer one.
            ~select(later.id)
            .where(later.request_id == Match.request_id, later.decided_at > Match.decided_at)
            .exists(),
        )
        .limit(1)
    )
    if taken is not None:
        raise MatchTransitionConflictError(RESERVED)


def unavailable_caregivers(session: Session, request_id: uuid.UUID) -> frozenset[uuid.UUID]:
    """Who said no to this request (last answer). She can be asked again: plans change."""
    rows = session.scalars(
        select(AuditLog.details)
        .where(
            AuditLog.action == ANSWER_ACTION,
            AuditLog.details["request_id"].as_string() == str(request_id),
        )
        .order_by(AuditLog.id)
    )
    last = {str(row["caregiver_id"]): row["available"] for row in rows if row}
    return frozenset(uuid.UUID(i) for i, available in last.items() if not available)


def _lock(session: Session, match_id: uuid.UUID) -> tuple[CareRequest, Match]:
    request_id = session.scalar(select(Match.request_id).where(Match.id == match_id))
    if request_id is None:
        raise MatchNotFoundError("Match not found")
    care_request = session.scalar(
        select(CareRequest).where(CareRequest.id == request_id).with_for_update()
    )
    match = session.scalar(
        select(Match)
        .where(Match.id == match_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if care_request is None or match is None:
        raise MatchNotFoundError("Match not found")
    return care_request, match


def _chosen(session: Session, care_request: CareRequest, match: Match) -> MatchCandidate:
    """The candidate waiting for the caregiver's word, or a conflict."""
    if match.status is not MatchStatus.COMPLETED or match.selected_candidate_id is None:
        raise MatchTransitionConflictError("match has no selected candidate")
    if match.sent_at is not None:
        raise MatchTransitionConflictError("match proposal has already been sent")
    if care_request.status is not RequestStatus.PROPOSED:
        raise MatchTransitionConflictError(
            f"cannot ask the caregiver when request is {care_request.status.value}"
        )
    return session.get_one(MatchCandidate, match.selected_candidate_id)


def _ask_email(first_name: str, link: str) -> str:
    return (
        f"Ciao {first_name.strip()},\n\n"
        "stiamo cercando una badante per una famiglia e abbiamo pensato a te.\n"
        "Apri questo link per vedere orari, periodo e zona, e dirci se sei disponibile:\n\n"
        f"{link}\n\n"
        f"Il link vale per {ASK_LIFETIME.days} giorni e per una sola risposta. "
        "Non condividerlo con altre persone.\n\n"
        "Se dici di sì, proponiamo il tuo nome alla famiglia. Se dici di no non succede nulla: "
        "ti contatteremo per altre richieste.\n\n"
        "Il team di prontoBadante\n"
    )


def ask_by_email(
    session: Session, match_id: uuid.UUID, actor: User, request: Request | None = None
) -> Match:
    """Email the question. Asking again replaces the previous link."""
    care_request, match = _lock(session, match_id)
    candidate = _chosen(session, care_request, match)
    if match.caregiver_confirmed_at is not None:
        raise MatchTransitionConflictError("the caregiver has already confirmed")
    caregiver = session.get_one(Caregiver, candidate.caregiver_id)
    match.ask_id = uuid.uuid4()
    match.caregiver_asked_at = datetime.now(UTC)
    base_url = get_settings().web_base_url.rstrip("/")
    # In the fragment: browsers never send it, so it stays out of every server log.
    link = f"{base_url}/proposta#{create_ask_token(match.id, match.ask_id)}"
    try:
        send_email(caregiver.email, ASK_EMAIL_SUBJECT, _ask_email(caregiver.first_name, link))
    except MailError as exc:
        session.rollback()
        log.warning("caregiver email failed for match %s: %s", match_id, exc)
        raise MatchMailDeliveryError(
            "Unable to email the caregiver, please try again later"
        ) from None
    audit(
        session,
        actor,
        "match.caregiver_asked",
        "match",
        str(match.id),
        request,
        request_id=str(care_request.id),
        caregiver_id=str(caregiver.id),
    )
    session.commit()
    return match


def _record(
    session: Session, match: Match, candidate: MatchCandidate, *, available: bool
) -> dict[str, object]:
    """Yes: the proposal can be sent. No: the operator chooses again."""
    caregiver = session.scalar(
        select(Caregiver).where(Caregiver.id == candidate.caregiver_id).with_for_update()
    )
    if available and (caregiver is None or caregiver.status is not CaregiverStatus.ACTIVE):
        raise MatchTransitionConflictError("caregiver is no longer active")
    clear_ask(match)
    if available:
        match.caregiver_confirmed_at = datetime.now(UTC)
    else:
        match.selected_candidate_id = None
        match.decided_at = None
        match.decided_by = None
    return {
        "request_id": str(match.request_id),
        "caregiver_id": str(candidate.caregiver_id),
        "available": available,
    }


def record_phone_answer(
    session: Session,
    match_id: uuid.UUID,
    available: bool,
    actor: User,
    request: Request | None = None,
) -> Match:
    """The operator called her. Also corrects a yes given before the family was contacted."""
    care_request, match = _lock(session, match_id)
    candidate = _chosen(session, care_request, match)
    details = _record(session, match, candidate, available=available)
    audit(session, actor, ANSWER_ACTION, "match", str(match.id), request, **details)
    session.commit()
    return match


def undo_choice(
    session: Session, match_id: uuid.UUID, actor: User, request: Request | None = None
) -> Match:
    """Before the family is contacted the operator can choose again, e.g. nobody answers."""
    care_request, match = _lock(session, match_id)
    candidate = _chosen(session, care_request, match)
    clear_ask(match)
    match.selected_candidate_id = None
    match.decided_at = None
    match.decided_by = None
    audit(
        session,
        actor,
        "match.choice_undone",
        "match",
        str(match.id),
        request,
        request_id=str(care_request.id),
        caregiver_id=str(candidate.caregiver_id),
    )
    session.commit()
    return match


def _open_question(session: Session, token: str) -> tuple[CareRequest, Match, MatchCandidate]:
    """Raises InvalidFamilyTokenError (bad link) or a conflict (answered, replaced, closed)."""
    match_id, ask_id = verify_ask_token(token)
    try:
        care_request, match = _lock(session, match_id)
        if match.ask_id != ask_id:
            raise MatchTransitionConflictError("ask_id replaced")
        return care_request, match, _chosen(session, care_request, match)
    except (MatchNotFoundError, MatchTransitionConflictError):
        raise MatchTransitionConflictError("this proposal is no longer open") from None


def view_ask(session: Session, token: str) -> CaregiverAskOut:
    """The work, without anything that says who the family is."""
    care_request, _match, candidate = _open_question(session, token)
    recipient = care_request.care_recipient
    municipality = session.get_one(Municipality, recipient.municipality_code)
    distance = candidate.distance_km
    return CaregiverAskOut(
        care_type=care_request.care_type,
        weekdays=sorted(care_request.weekdays),
        start_time=care_request.start_time,
        end_time=care_request.end_time,
        start_date=care_request.start_date,
        end_date=care_request.end_date,
        municipality_name=municipality.name,
        distance_km=None if distance is None else round(Decimal(distance)),
        skills=sorted({NEED_SKILLS[FunctionalNeed(n)] for n in recipient.functional_needs}),
        needs_driver=care_request.needs_driver,
        private_room_available=care_request.private_room_available
        if care_request.care_type is AvailabilityType.LIVE_IN
        else None,
    )


def answer_ask(
    session: Session, token: str, available: bool, request: Request | None = None
) -> None:
    _care_request, match, candidate = _open_question(session, token)
    operator = match.decided_by  # a no clears it
    details = _record(session, match, candidate, available=available)
    tell_staff(session, match.request_id, Notice.CAREGIVER_ANSWERED, only=operator)
    session.add(
        AuditLog(
            actor_kind="caregiver",
            action=ANSWER_ACTION,
            entity_type="match",
            entity_id=str(match.id),
            ip=request_ip(request),
            details=details,
        )
    )
    session.commit()

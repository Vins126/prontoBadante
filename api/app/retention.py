"""Erasure of what is too old (#67): every night, from `app/daily.py`.

- Family requests: 12 months after they were closed or cancelled.
- Rejected applications: 6 months after the rejection, account included.

    uv run python -m app.retention            # counts only, changes nothing
    uv run python -m app.retention --erase    # what the nightly job does

What stays of a request is a row of `past_outcomes` for each answer: the year, the kind of care,
the scores and how it went, with no id, place, date or text. Audit rows stay too, because they say
what the staff did, but their address and details go: their ids no longer lead to anybody.
Open requests are never touched, however old: closing them is a choice of the operator.
"""

import argparse
import logging
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, Date, cast, delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.audit import audit
from app.auth.passwords import email_key_of
from app.db import get_engine
from app.llm.demo import SIMULATED_MODEL
from app.matching.caregiver_ask import ensure_not_reserved
from app.matching.commitments import commitments_of
from app.matching.outcome_errors import MatchTransitionConflictError
from app.models import (
    AuditLog,
    Caregiver,
    CareRecipient,
    CareRequest,
    Job,
    LlmCall,
    Match,
    MatchCandidate,
    PastOutcome,
    Qualification,
    Requester,
    RequestNote,
    User,
)
from app.models.enums import CaregiverStatus, RequestStatus

log = logging.getLogger("retention")

ROME = ZoneInfo("Europe/Rome")
REQUEST_MONTHS = 12
APPLICATION_MONTHS = 6


class StillInUseError(Exception):
    """The care, or a proposal, is still going on: it has to end first."""


@dataclass(frozen=True)
class Expired:
    requests: list[uuid.UUID]
    applications: list[uuid.UUID]


def _months_ago(when: ColumnElement[datetime], months: int, today: date) -> ColumnElement[bool]:
    """Calendar months, on the date in Rome: closed on 31 August, six months end on 28 February."""
    day = cast(func.timezone("Europe/Rome", when), Date)
    return cast(day + func.make_interval(0, months), Date) <= today


def find_expired(session: Session, today: date) -> Expired:
    return Expired(
        requests=list(
            session.scalars(
                select(CareRequest.id)
                .where(
                    CareRequest.status.in_([RequestStatus.CLOSED, RequestStatus.CANCELLED]),
                    _months_ago(
                        func.coalesce(CareRequest.closed_at, CareRequest.updated_at),
                        REQUEST_MONTHS,
                        today,
                    ),
                )
                .order_by(CareRequest.id)
            )
        ),
        applications=list(
            session.scalars(
                select(Caregiver.id)
                .where(
                    Caregiver.status == CaregiverStatus.REJECTED,
                    _months_ago(
                        func.coalesce(Caregiver.reviewed_at, Caregiver.updated_at),
                        APPLICATION_MONTHS,
                        today,
                    ),
                )
                .order_by(Caregiver.id)
            )
        ),
    )


def _clean_audit(session: Session, ids: list[uuid.UUID], user_id: uuid.UUID | None = None) -> None:
    about = AuditLog.entity_id.in_([str(i) for i in ids])
    session.execute(update(AuditLog).where(about).values(details=None))
    session.execute(update(AuditLog).where(about, AuditLog.actor_kind != "user").values(ip=None))
    if user_id is not None:
        session.execute(
            update(AuditLog)
            .where(AuditLog.actor_user_id == user_id)
            .values(actor_user_id=None, ip=None, details=None)
        )


def _keep_outcome(session: Session, request: CareRequest, match: Match) -> None:
    """The numbers of an answer, before the caregiver or the family goes."""
    chosen = next((c for c in match.candidates if c.id == match.selected_candidate_id), None)
    if match.outcome is None or chosen is None or match.model == SIMULATED_MODEL:
        return
    session.add(
        PastOutcome(
            year=(request.closed_at or request.updated_at).astimezone(ROME).year,
            care_type=request.care_type.value,
            outcome=match.outcome.value,
            follow_up_status=match.follow_up_status.value if match.follow_up_status else None,
            rank=chosen.rank,
            # The numbers only: the reasons next to them are sentences about people.
            criterion_scores={
                name: value["score"]
                for name, value in chosen.criterion_scores.items()
                if isinstance(value, dict)
            },
            model=match.model,
            prompt_version=match.prompt_version,
            weights_version=match.weights_version,
        )
    )


def erase_request(session: Session, request_id: uuid.UUID) -> bool:
    """Erase a request, the family and the person cared for. The caller commits.

    False: already gone. It does not look at dates or status: the caller has chosen.
    """
    request = session.get(CareRequest, request_id, with_for_update=True, populate_existing=True)
    if request is None:
        return False
    matches = list(session.scalars(select(Match).where(Match.request_id == request_id)))
    match_ids = [match.id for match in matches]
    for match in matches:
        _keep_outcome(session, request, match)
    session.flush()
    candidates = list(
        session.scalars(select(MatchCandidate.id).where(MatchCandidate.match_id.in_(match_ids)))
    )
    requester_id, recipient_id = request.requester_id, request.care_recipient_id
    # Costs and timings of the calls stay, without the request they were made for.
    session.execute(
        update(LlmCall).where(LlmCall.match_id.in_(match_ids)).values(match_id=None, error=None)
    )
    session.execute(
        delete(Job).where(
            Job.payload["match_id"].astext.in_([str(i) for i in match_ids])
            | (Job.payload["request_id"].astext == str(request_id))
        )
    )
    session.execute(update(Match).where(Match.id.in_(match_ids)).values(selected_candidate_id=None))
    session.execute(delete(Match).where(Match.id.in_(match_ids)))  # candidates follow
    session.execute(delete(CareRequest).where(CareRequest.id == request_id))
    shared = CareRequest.care_recipient_id == recipient_id
    if session.scalar(select(func.count()).select_from(CareRequest).where(shared)) == 0:
        session.execute(delete(CareRecipient).where(CareRecipient.id == recipient_id))
    in_use = or_(
        select(CareRequest.id).where(CareRequest.requester_id == requester_id).exists(),
        select(CareRecipient.id).where(CareRecipient.requester_id == requester_id).exists(),
    )
    session.execute(delete(Requester).where(Requester.id == requester_id, ~in_use))
    _clean_audit(session, [request_id, requester_id, recipient_id, *match_ids, *candidates])
    session.expire_all()
    return True


def erase_caregiver(session: Session, caregiver_id: uuid.UUID) -> bool:
    """Erase a caregiver, with the account and the place in old matches. The caller commits.

    False: already gone. `StillInUseError`: placed with a family, or in an open proposal.
    """
    caregiver = session.get(Caregiver, caregiver_id, with_for_update=True, populate_existing=True)
    if caregiver is None:
        return False
    if caregiver.status is CaregiverStatus.BUSY or commitments_of(session, [caregiver_id]):
        raise StillInUseError("caregiver is placed with a family")
    try:
        ensure_not_reserved(session, caregiver_id)
    except MatchTransitionConflictError:
        raise StillInUseError("caregiver is in an open proposal") from None
    candidates = _leave_matches(session, caregiver)
    session.execute(delete(Job).where(Job.payload["caregiver_id"].astext == str(caregiver_id)))
    user_id, caregiver_email = caregiver.user_id, caregiver.email
    qualifications = list(
        session.scalars(select(Qualification.id).where(Qualification.caregiver_id == caregiver_id))
    )
    session.execute(delete(Caregiver).where(Caregiver.id == caregiver_id))  # her lists follow
    ids = [caregiver_id, *candidates, *qualifications, *([user_id] if user_id else [])]
    _clean_audit(session, ids, user_id)
    # Login attempts and password requests carry a keyed hash of the address.
    session.execute(
        update(AuditLog)
        .where(AuditLog.details["email_key"].as_string() == email_key_of(caregiver_email))
        .values(ip=None, details=None)
    )
    if user_id is not None:
        session.execute(delete(User).where(User.id == user_id))
    session.expire_all()
    return True


def _leave_matches(session: Session, caregiver: Caregiver) -> list[uuid.UUID]:
    """The families keep their searches, without her row and without the notes that name her."""
    found = session.execute(
        select(Match, CareRequest, MatchCandidate)
        .join(CareRequest, CareRequest.id == Match.request_id)
        .join(MatchCandidate, MatchCandidate.match_id == Match.id)
        .where(MatchCandidate.caregiver_id == caregiver.id)
        .with_for_update(of=Match)
    ).all()
    names = re.compile(
        rf"\b({re.escape(caregiver.first_name)}|{re.escape(caregiver.last_name)})\b", re.IGNORECASE
    )
    for match, request, candidate in found:
        chosen = match.selected_candidate_id == candidate.id
        if chosen:
            _keep_outcome(session, request, match)
            match.selected_candidate_id = None
        for column in ("operator_note", "sent_note", "outcome_note", "follow_up_note"):
            note = getattr(match, column)
            if note and (chosen or names.search(note)):
                setattr(match, column, None)
    requests = {request.id for _, request, _ in found}
    for written in session.scalars(select(RequestNote).where(RequestNote.request_id.in_(requests))):
        if names.search(written.text):
            session.delete(written)
    session.flush()
    ids = [candidate.id for _, _, candidate in found]
    session.execute(delete(MatchCandidate).where(MatchCandidate.id.in_(ids)))
    return ids


def erase_expired(session: Session, today: date | None = None) -> tuple[int, int]:
    """One transaction for each person: a problem with one does not keep the others."""
    expired = find_expired(session, today or datetime.now(ROME).date())
    session.commit()
    done = [0, 0]
    failed = 0
    kinds = (
        (expired.requests, erase_request, "retention.request_erased", "care_request"),
        (expired.applications, erase_caregiver, "retention.application_erased", "caregiver"),
    )
    for index, (ids, erase, action, entity_type) in enumerate(kinds):
        for entity_id in ids:
            try:
                if erase(session, entity_id):
                    audit(session, None, action, entity_type, str(entity_id))
                    done[index] += 1
                session.commit()
            except Exception as exc:
                session.rollback()
                failed += 1
                log.warning("not erased %s: %s", entity_id, type(exc).__name__)
    if failed:
        # The job is tried again and then shows up as failed: nobody must believe it is done.
        raise RuntimeError(f"{failed} expired records could not be erased")
    return done[0], done[1]


def main() -> None:
    parser = argparse.ArgumentParser(description="Erase what is older than the promised limits.")
    parser.add_argument("--erase", action="store_true", help="without it, only the counts")
    args = parser.parse_args()
    with Session(get_engine()) as session:
        if args.erase:
            requests, applications = erase_expired(session)
        else:
            found = find_expired(session, datetime.now(UTC).astimezone(ROME).date())
            requests, applications = len(found.requests), len(found.applications)
    verb = "erased" if args.erase else "to erase"
    print(f"{verb}: {requests} requests, {applications} rejected applications")


if __name__ == "__main__":
    main()

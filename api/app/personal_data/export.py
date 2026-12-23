"""The copy of a person's data (arts. 15 and 20 GDPR): JSON for a machine, text for a person."""

import uuid
from collections.abc import Iterable, Mapping
from datetime import UTC, date, datetime, time
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, or_, select
from sqlalchemy.orm import Session

from app.families.callbacks import canonical_phone
from app.models import (
    AuditLog,
    Base,
    CallbackRequest,
    Caregiver,
    CareRequest,
    LlmCall,
    Match,
    MatchCandidate,
    MatchScore,
    Requester,
    RequestNote,
    User,
)
from app.personal_data.fields import (
    CAREGIVER,
    FAMILY,
    ONLY_IF_CHOSEN,
    SECTIONS,
    TO_READ,
    VALUES,
)
from app.phone.drafts import drafts_of
from app.schemas.admin import PersonalDataOut, PersonalFileOut

ROME = ZoneInfo("Europe/Rome")
Row = dict[str, Any]


def export_request(session: Session, request_id: uuid.UUID) -> PersonalDataOut | None:
    """The request, who sent it and who is cared for. Caregivers are left out: only the scores."""
    request = session.get(CareRequest, request_id)
    if request is None:
        return None
    requester, recipient = request.requester, request.care_recipient
    matches = list(
        session.scalars(
            select(Match).where(Match.request_id == request_id).order_by(Match.created_at)
        )
    )
    match_ids = [match.id for match in matches]
    ids = [request_id, requester.id, recipient.id, *match_ids]
    data = _pick(
        FAMILY,
        {
            "requesters": [requester],
            "care_recipients": [recipient],
            "care_requests": [request],
            "callback_requests": _callbacks(session, requester),
            "phone_drafts": drafts_of(session, requester.phone),
            "matches": matches,
            "request_notes": session.scalars(
                select(RequestNote)
                .where(RequestNote.request_id == request_id)
                .order_by(RequestNote.created_at)
            ),
            "match_candidates": [c for match in matches for c in match.candidates],
            "llm_calls": session.scalars(
                select(LlmCall).where(LlmCall.match_id.in_(match_ids)).order_by(LlmCall.created_at)
            ),
            "audit_logs": _audit_rows(session, ids),
        },
    )
    for row in data["match_candidates"]:
        # The reason next to each score describes the caregiver.
        row["criterion_scores"] = {
            name: value["score"] if isinstance(value, dict) else value
            for name, value in row["criterion_scores"].items()
        }
    others = session.scalars(
        select(CareRequest.id)
        .join(Requester, Requester.id == CareRequest.requester_id)
        .where(Requester.email.ilike(_literal(requester.email), escape="\\"))
        .where(CareRequest.id != request_id)
        .order_by(CareRequest.created_at)
    )
    return _answer(FAMILY, data, "della famiglia", list(others))


def export_caregiver(session: Session, caregiver_id: uuid.UUID) -> PersonalDataOut | None:
    caregiver = session.get(Caregiver, caregiver_id)
    if caregiver is None:
        return None
    account = session.get(User, caregiver.user_id) if caregiver.user_id else None
    proposals = session.execute(
        select(Match, MatchCandidate)
        .join(MatchCandidate, MatchCandidate.match_id == Match.id)
        .where(MatchCandidate.caregiver_id == caregiver_id)
        .order_by(Match.created_at)
    ).all()
    ids = [caregiver_id, *(q.id for q in caregiver.qualifications)]
    audit_rows = _audit_rows(session, ids, account)
    with_file = [q for q in caregiver.qualifications if q.document]
    data = _pick(
        CAREGIVER,
        {
            "caregivers": [caregiver],
            "users": [account] if account else [],
            "caregiver_languages": caregiver.languages,
            "qualifications": caregiver.qualifications,
            "qualification_documents": [q.document for q in with_file if q.document],
            "caregiver_skills": caregiver.skills,
            "availabilities": caregiver.availabilities,
            "match_candidates": [candidate for _, candidate in proposals],
            "match_scores": session.scalars(
                select(MatchScore)
                .join(Match, Match.id == MatchScore.match_id)
                .where(MatchScore.caregiver_id == caregiver_id)
                .order_by(Match.created_at)
            ),
            "matches": [match for match, _ in proposals],
            "audit_logs": audit_rows,
        },
    )
    for (match, candidate), row in zip(proposals, data["matches"], strict=True):
        if match.selected_candidate_id != candidate.id:
            for column in ONLY_IF_CHOSEN:
                del row[column]
    for entry, row in zip(audit_rows, data["audit_logs"], strict=True):
        if account is None or entry.actor_user_id != account.id:
            del row["ip"]  # the address of whoever looked at the profile
    answer = _answer(CAREGIVER, data, "della badante", [])
    answer.files = [
        PersonalFileOut(
            label=f"{q.title or q.issuer}, {q.issued_on:%d/%m/%Y}",
            path=f"/caregivers/{caregiver_id}/qualifications/{q.id}/document",
        )
        for q in with_file
    ]
    return answer


def _literal(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _callbacks(session: Session, requester: Requester) -> list[CallbackRequest]:
    if not requester.phone:
        return []
    phone = canonical_phone(requester.phone)
    return list(session.scalars(select(CallbackRequest).where(CallbackRequest.phone == phone)))


def _audit_rows(
    session: Session, ids: Iterable[uuid.UUID], account: User | None = None
) -> list[AuditLog]:
    about: ColumnElement[bool] = AuditLog.entity_id.in_([str(i) for i in ids])
    if account is not None:
        about = or_(
            about, AuditLog.actor_user_id == account.id, AuditLog.entity_id == str(account.id)
        )
    return list(session.scalars(select(AuditLog).where(about).order_by(AuditLog.id)))


def _pick(
    fields: Mapping[str, Mapping[str, str]], found: Mapping[str, Iterable[Base]]
) -> dict[str, list[Row]]:
    return {
        table: [
            {column: _plain(getattr(row, column)) for column in columns} for row in found[table]
        ]
        for table, columns in fields.items()
    }


def _plain(value: object) -> object:
    """As JSON: dates in ISO 8601, times in UTC, everything unknown as text."""
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat()
    if value is None or isinstance(value, bool | int | float):
        return value
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_plain(item) for item in value]
    return value.isoformat() if isinstance(value, date | time) else str(value)


def _answer(
    fields: Mapping[str, Mapping[str, str]],
    data: dict[str, list[Row]],
    whose: str,
    others: list[uuid.UUID],
) -> PersonalDataOut:
    now = datetime.now(UTC)
    to_read = [
        f"{SECTIONS[table]}: {fields[table][column]}"
        for table, rows in data.items()
        for column in fields[table]
        if column in TO_READ and any(row.get(column) for row in rows)
    ]
    return PersonalDataOut(
        generated_at=now,
        data=data,
        summary=_summary(fields, data, whose, now),
        texts_to_read=to_read,
        files=[],
        other_request_ids=others,
    )


def _summary(
    fields: Mapping[str, Mapping[str, str]],
    data: Mapping[str, list[Row]],
    whose: str,
    now: datetime,
) -> str:
    lines = [
        f"DATI {whose.upper()}",
        f"Copia del {_human('', now.isoformat())}. Gli orari sono quelli italiani.",
    ]
    for table, rows in data.items():
        if not rows:
            continue
        lines += ["", SECTIONS[table].upper()]
        for index, row in enumerate(rows):
            shown = [
                (fields[table][column], _human(column, value))
                for column, value in row.items()
                if value not in (None, [], {}, "")
            ]
            if len(rows) == 1:
                lines += [f"{label}: {value}" for label, value in shown]
            else:
                lines.append(f"{index + 1}. " + "; ".join(f"{a}: {b}" for a, b in shown))
    return "\n".join(lines) + "\n"


def _human(column: str, value: object) -> str:
    if isinstance(value, bool):
        return "sì" if value else "no"
    if isinstance(value, dict):
        parts = []
        for key, item in value.items():
            name = VALUES.get(column, {}).get(key, key)
            if isinstance(item, dict) and "score" in item:
                item = f"{item['score']} ({item.get('reason') or '-'})"
            parts.append(f"{name} {_human(key, item)}")
        return ", ".join(parts)
    if isinstance(value, list):
        return ", ".join(_human(column, item) for item in value)
    text = str(value)
    if column in VALUES:
        return VALUES[column].get(text, text)
    if column not in TO_READ:
        text = _italian_date(text)
    return text


def _italian_date(text: str) -> str:
    """Dates and times as an Italian reads them; anything else as it is."""
    try:
        if len(text) == 10 and text[4] == "-":
            return date.fromisoformat(text).strftime("%d/%m/%Y")
        if len(text) > 19 and text[10] == "T":
            return datetime.fromisoformat(text).astimezone(ROME).strftime("%d/%m/%Y %H:%M")
        if len(text) == 8 and text[2] == text[5] == ":":
            return time.fromisoformat(text).strftime("%H:%M")
    except ValueError:
        pass
    return text

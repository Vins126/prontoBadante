# ruff: noqa: F401, F811 - the fixtures imported below are also arguments
"""Copy and erasure of a person's data, for the admin (#96)."""

import json
import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AuditLog,
    Base,
    CallbackRequest,
    Caregiver,
    CareRequest,
    Match,
    MatchCandidate,
    PhoneDraft,
    RequestNote,
    User,
)
from app.models.enums import CaregiverStatus, RequestStatus, Role
from app.personal_data.fields import CAREGIVER, FAMILY, LEFT_OUT, NOT_PERSONAL, SECTIONS, VALUES
from tests.test_matching_pipeline import seeded, session
from tests.test_retention import (
    _application,
    _audit,
    _family,
    _match,
    _tables_with,
    leave_nothing,
)


@pytest.fixture
def admin(session: Session, as_role) -> User:
    user = as_role(Role.ADMIN)
    user.id = session.scalar(select(User.id).where(User.role == Role.ADMIN))
    return user


def _mark() -> str:
    return f"zz{uuid.uuid4().hex[:16]}"


def test_every_column_is_exported_or_left_out_on_purpose() -> None:
    tables = {t.name: {c.name for c in t.columns} for t in Base.metadata.sorted_tables}
    covered = set(FAMILY) | set(CAREGIVER)
    assert covered | set(NOT_PERSONAL) == set(tables), "a new table: is it about a person?"
    assert not covered & set(NOT_PERSONAL)
    assert covered == set(SECTIONS)
    for name in covered:
        exported = set(FAMILY.get(name, {})) | set(CAREGIVER.get(name, {}))
        left_out = set(LEFT_OUT.get(name, {}))
        assert exported | left_out == tables[name], f"{name}: export the column or say why not"
        assert not exported & left_out, name


def test_every_closed_vocabulary_has_italian_names() -> None:
    for fields in (FAMILY, CAREGIVER):
        for table, columns in fields.items():
            for column in columns:
                kind = Base.metadata.tables[table].c[column].type
                kind = getattr(kind, "item_type", kind)
                if (enum := getattr(kind, "enum_class", None)) and column != "ccnl_level":
                    missing = {item.value for item in enum} - set(VALUES.get(column, {}))
                    assert not missing, (table, column, missing)


@pytest.mark.parametrize("role", [Role.OPERATOR, Role.CAREGIVER])
def test_only_the_admin(client: TestClient, as_role, role: Role) -> None:
    as_role(role)
    for kind in ("requests", "caregivers"):
        path = f"/admin/{kind}/{uuid.uuid4()}"
        assert client.get(f"{path}/personal-data").status_code == 403
        assert client.delete(path).status_code == 403


def test_nobody_without_an_account(client: TestClient) -> None:
    assert client.delete(f"/admin/requests/{uuid.uuid4()}").status_code == 401
    assert client.get(f"/admin/requests/{uuid.uuid4()}/personal-data").status_code == 401


@pytest.mark.db
def test_the_copy_for_a_family(client: TestClient, session: Session, admin: User) -> None:
    mark, caregiver_mark = _mark(), _mark()
    request = _family(session, mark)
    request.requester.phone = "+39 000 1234567"
    session.add(CallbackRequest(first_name=mark, phone="+390001234567"))
    session.add(PhoneDraft(phone="+390001234567", answers={}, created_at=datetime.now(UTC)))
    session.add(RequestNote(request_id=request.id, text=mark))
    match = _match(session, request, mark)
    candidate = session.get(MatchCandidate, match.selected_candidate_id)
    candidate.strengths = [caregiver_mark]
    candidate.criterion_scores = {"skills_fit": {"score": 4, "reason": caregiver_mark}}
    second = _family(session, mark, RequestStatus.SUBMITTED)
    second.requester.email = f"{mark.upper()}@example.org"
    _audit(session, request.id, "user", mark, admin.id)
    caregiver_id = candidate.caregiver_id
    session.commit()

    response = client.get(f"/admin/requests/{request.id}/personal-data")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    data = body["data"]
    assert set(data) == set(FAMILY)
    assert {table: len(rows) for table, rows in data.items()} == dict.fromkeys(FAMILY, 1)
    assert data["care_recipients"][0]["street"] == mark
    assert data["care_requests"][0]["extracted"] == {"summary": mark}
    assert data["match_candidates"][0]["criterion_scores"] == {"skills_fit": 4}
    # Nothing about the caregiver, nor about who works here.
    text = json.dumps(body)
    assert caregiver_mark not in text
    assert str(caregiver_id) not in text
    assert str(admin.id) not in text
    assert "203.0.113.7" not in text

    assert body["other_request_ids"] == [str(second.id)]
    assert "Richiesta: Testo libero" in body["texts_to_read"]
    assert "Note interne: Nota interna" in body["texts_to_read"]
    summary = body["summary"]
    assert "PERSONA ASSISTITA" in summary
    assert "Tipo di assistenza: giorno" in summary
    assert "Chiusa il: 10/03/2026 10:00" in summary  # 9:00 UTC
    assert "Dalle: 09:00" in summary
    assert "Voti da 1 a 5: competenze 4" in summary

    [row] = session.scalars(
        select(AuditLog).where(
            AuditLog.action == "privacy.request_exported", AuditLog.entity_id == str(request.id)
        )
    ).all()
    assert (row.actor_user_id, row.entity_id, row.details) == (admin.id, str(request.id), None)


@pytest.mark.db
def test_the_copy_for_a_caregiver(client: TestClient, session: Session, admin: User) -> None:
    mark, family_mark = _mark(), _mark()
    caregiver = _application(session, mark, CaregiverStatus.ACTIVE)
    request = _family(session, family_mark)
    chosen, not_chosen = (_match(session, request, family_mark) for _ in range(2))
    chosen.created_at = datetime(2026, 12, 1, tzinfo=UTC)  # before the other: the copy is in order
    row = session.get(MatchCandidate, chosen.selected_candidate_id)
    row.caregiver_id, row.strengths, row.weaknesses = caregiver.id, [mark], []
    row.criterion_scores = {"skills_fit": {"score": 4, "reason": mark}}
    session.add(
        MatchCandidate(
            match_id=not_chosen.id,
            caregiver_id=caregiver.id,
            rank=3,
            score_percent=50,
            criterion_scores={},
            strengths=[],
            weaknesses=[],
        )
    )
    _audit(session, caregiver.id, "user", "x", admin.id)
    _audit(session, uuid.uuid4(), "user", "x", caregiver.user_id)
    session.commit()

    body = client.get(f"/admin/caregivers/{caregiver.id}/personal-data").json()
    data = body["data"]
    assert set(data) == set(CAREGIVER)
    assert data["caregivers"][0]["birth_date"] == "1980-01-01"
    assert data["users"][0]["email"] == f"{mark}@example.org"
    assert data["match_candidates"][0]["criterion_scores"]["skills_fit"]["reason"] == mark
    # What the family answered is hers to know only where she was the choice.
    assert [r.get("outcome") for r in data["matches"]] == ["accepted", None]
    assert "outcome" not in data["matches"][1]
    # The address of whoever read the profile is not hers.
    assert ["ip" in r for r in data["audit_logs"]] == [False, True]
    text = json.dumps(body)
    assert family_mark not in text
    assert str(request.id) not in text
    assert "password" not in text.replace("account con password", "")
    assert "Voti da 1 a 5, con i motivi: competenze 4 (" in body["summary"]
    assert "Tipo: operatore socio-sanitario (OSS)" in body["summary"]
    assert "Punti di forza" in " ".join(body["texts_to_read"])


@pytest.mark.db
def test_an_open_request_cannot_be_erased(
    client: TestClient, session: Session, admin: User
) -> None:
    over = {RequestStatus.CLOSED, RequestStatus.CANCELLED}
    requests = {status: _family(session, _mark(), status).id for status in RequestStatus}
    session.commit()
    for status, request_id in requests.items():
        expected = 204 if status in over else 409
        assert client.delete(f"/admin/requests/{request_id}").status_code == expected, status
        session.expire_all()
        assert (session.get(CareRequest, request_id) is None) is (status in over)


@pytest.mark.db
def test_erasing_a_family_on_request(client: TestClient, session: Session, admin: User) -> None:
    mark = _mark()
    request = _family(session, mark)
    request.requester.phone = "+39 000 7654321"
    session.add(CallbackRequest(first_name=mark, phone="+390007654321"))
    answers = {"requester_first_name": mark}
    session.add(PhoneDraft(phone="+390007654321", answers=answers, created_at=datetime.now(UTC)))
    _match(session, request, mark)
    session.commit()
    request_id = str(request.id)
    path = f"/admin/requests/{request_id}"
    assert client.delete(path).status_code == 204
    assert _tables_with(session, mark) == []
    assert client.delete(path).status_code == 404
    assert client.get(f"{path}/personal-data").status_code == 404
    [row] = session.scalars(
        select(AuditLog).where(
            AuditLog.action == "privacy.request_erased", AuditLog.entity_id == request_id
        )
    )
    assert (row.actor_user_id, row.details) == (admin.id, None)


@pytest.mark.db
def test_erasing_a_caregiver_on_request(client: TestClient, session: Session, admin: User) -> None:
    mark = _mark()
    caregiver_id = _application(session, mark, CaregiverStatus.ACTIVE).id
    busy_id = _application(session, _mark(), CaregiverStatus.BUSY).id
    session.commit()
    assert client.delete(f"/admin/caregivers/{busy_id}").status_code == 409
    assert client.delete(f"/admin/caregivers/{caregiver_id}").status_code == 204
    assert _tables_with(session, mark) == []
    assert client.delete(f"/admin/caregivers/{caregiver_id}").status_code == 404
    assert session.get(Caregiver, busy_id) is not None
    actions = session.scalars(
        select(AuditLog.action).where(AuditLog.entity_id == str(caregiver_id))
    )
    assert actions.all() == ["privacy.caregiver_erased"]

"""B2 caregiver review API (docs/specs/B2-caregiver-review-api.md).

Needs PostgreSQL (DATABASE_URL): the schema comes from the Alembic
migrations and every test starts from empty tables.
"""

import os
import uuid
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event, select, text
from sqlalchemy.orm import Session

from app.db import get_engine
from app.main import app
from app.models import (
    AuditLog,
    Availability,
    Base,
    Caregiver,
    CaregiverLanguage,
    CaregiverSkill,
    Municipality,
    Qualification,
    User,
)
from app.models.enums import (
    AvailabilityType,
    CaregiverStatus,
    CcnlLevel,
    Gender,
    LanguageLevel,
    QualificationType,
    Role,
    Skill,
)
from app.security import current_user

pytestmark = pytest.mark.db

API = Path(__file__).resolve().parents[1]
MUNICIPALITY_CODE = "037006"


def _truncate(engine: Engine) -> None:
    tables = ", ".join(f'"{name}"' for name in Base.metadata.tables)
    with engine.begin() as connection:
        connection.execute(text(f"TRUNCATE TABLE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture(scope="module")
def engine() -> Iterator[Engine]:
    cfg = Config(str(API / "alembic.ini"))
    cfg.set_main_option("script_location", str(API / "migrations"))
    command.upgrade(cfg, "head")
    engine = create_engine(os.environ["DATABASE_URL"])
    yield engine
    _truncate(engine)
    engine.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    _truncate(engine)
    with Session(engine, expire_on_commit=False) as session:
        session.add(
            Municipality(
                istat_code=MUNICIPALITY_CODE,
                name="Bologna",
                province="BO",
                region="Emilia-Romagna",
                cap="40121",
                lat=44.4949,
                lon=11.3426,
            )
        )
        session.add_all(
            [
                User(
                    id=uuid.uuid4(),
                    email="operator@example.org",
                    full_name="Operator Example",
                    role=Role.OPERATOR,
                    password_hash="x",
                    totp_enabled=True,
                ),
                User(
                    id=uuid.uuid4(),
                    email="admin@example.org",
                    full_name="Admin Example",
                    role=Role.ADMIN,
                    password_hash="x",
                    totp_enabled=True,
                ),
                User(
                    id=uuid.uuid4(),
                    email="caregiver-user@example.org",
                    full_name="Caregiver Example",
                    role=Role.CAREGIVER,
                    password_hash="x",
                ),
            ]
        )
        session.commit()
        yield session


@pytest.fixture(autouse=True)
def clear_dependency_overrides() -> Iterator[None]:
    yield
    app.dependency_overrides.clear()


def authenticate(session: Session, email: str = "operator@example.org") -> User:
    session.expire_all()
    stored = session.scalar(select(User).where(User.email == email))
    assert stored is not None
    user = User(
        id=stored.id,
        email=stored.email,
        full_name=stored.full_name,
        role=stored.role,
        password_hash="x",
        totp_enabled=stored.totp_enabled,
        is_active=True,
    )
    app.dependency_overrides[current_user] = lambda: user
    return user


@pytest.fixture
def staff(session: Session) -> User:
    return authenticate(session)


def make_caregiver(
    session: Session,
    *,
    first_name: str = "Anna",
    last_name: str = "Rossi",
    municipality_code: str = MUNICIPALITY_CODE,
    status: CaregiverStatus = CaregiverStatus.CANDIDATE,
    created_at: datetime | None = None,
    ccnl_level: CcnlLevel | None = None,
    review_note: str | None = None,
) -> Caregiver:
    suffix = uuid.uuid4().hex[:12]
    caregiver = Caregiver(
        id=uuid.uuid4(),
        first_name=first_name,
        last_name=last_name,
        birth_date=date(1990, 1, 1),
        gender=Gender.FEMALE,
        email=f"caregiver-{suffix}@example.org",
        phone="+39 000 0000000",
        municipality_code=municipality_code,
        bio="Synthetic biography",
        status=status,
        ccnl_level=ccnl_level,
        review_note=review_note,
        created_at=created_at or datetime(2026, 1, 1, tzinfo=UTC),
        updated_at=created_at or datetime(2026, 1, 1, tzinfo=UTC),
    )
    caregiver.languages = [CaregiverLanguage(language="it", level=LanguageLevel.FLUENT)]
    caregiver.skills = [CaregiverSkill(skill=Skill.PERSONAL_CARE, years_experience=5)]
    caregiver.availabilities = [
        Availability(
            type=AvailabilityType.DAY,
            weekdays=[1, 2, 3],
            start_time=time(8, 0),
            end_time=time(14, 0),
            available_from=date(2026, 2, 1),
        )
    ]
    session.add(caregiver)
    session.commit()
    return caregiver


def make_qualification(
    session: Session,
    caregiver: Caregiver,
    *,
    type: QualificationType = QualificationType.OSS,
    verified: bool = False,
    expires_on: date | None = date(2099, 1, 15),
) -> Qualification:
    qualification = Qualification(
        id=uuid.uuid4(),
        caregiver_id=caregiver.id,
        type=type,
        title="Synthetic OSS certificate",
        issuer="Example Institute",
        issued_on=date(2024, 1, 15),
        expires_on=expires_on,
        verified_at=datetime(2026, 1, 2, tzinfo=UTC) if verified else None,
    )
    session.add(qualification)
    session.commit()
    return qualification


def reload_caregiver(session: Session, caregiver_id: uuid.UUID) -> Caregiver:
    session.expire_all()
    caregiver = session.get(Caregiver, caregiver_id)
    assert caregiver is not None
    return caregiver


def audit_logs(session: Session) -> list[AuditLog]:
    session.expire_all()
    return list(session.scalars(select(AuditLog).order_by(AuditLog.id)).all())


def test_filter_search_and_pagination(client, session, staff) -> None:
    anna_rossi = make_caregiver(session, created_at=datetime(2026, 1, 5, tzinfo=UTC))
    anna_bianchi = make_caregiver(
        session,
        first_name="anna",
        last_name="Bianchi",
        status=CaregiverStatus.ACTIVE,
        ccnl_level=CcnlLevel.CS,
        created_at=datetime(2026, 1, 4, tzinfo=UTC),
    )
    marco_rossi = make_caregiver(
        session,
        first_name="Marco",
        created_at=datetime(2026, 1, 3, tzinfo=UTC),
    )
    make_caregiver(
        session,
        first_name="Giulia",
        last_name="Verdi",
        status=CaregiverStatus.SUSPENDED,
        ccnl_level=CcnlLevel.DS,
        created_at=datetime(2026, 1, 2, tzinfo=UTC),
    )
    make_caregiver(
        session,
        first_name="Luca",
        last_name="Neri",
        status=CaregiverStatus.REJECTED,
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
    )

    response = client.get("/caregivers")
    assert response.status_code == 200, response.text
    assert response.json()["total"] == 5
    assert [item["id"] for item in response.json()["items"]] == [
        str(anna_rossi.id),
        str(anna_bianchi.id),
        str(marco_rossi.id),
        response.json()["items"][3]["id"],
        response.json()["items"][4]["id"],
    ]
    assert set(response.json()["items"][0]) == {
        "id",
        "first_name",
        "last_name",
        "municipality_code",
        "municipality_name",
        "status",
        "created_at",
        "skills_changed_at",
    }

    candidates = client.get("/caregivers", params={"status": "candidate"})
    assert candidates.json()["total"] == 2
    assert [item["id"] for item in candidates.json()["items"]] == [
        str(anna_rossi.id),
        str(marco_rossi.id),
    ]

    for query, expected in [
        ("ROSSI", [anna_rossi.id, marco_rossi.id]),
        ("anna", [anna_rossi.id, anna_bianchi.id]),
        ("  marco   rossi ", [marco_rossi.id]),
        ("rossi marco", [marco_rossi.id]),
    ]:
        searched = client.get("/caregivers", params={"q": query})
        assert searched.status_code == 200, searched.text
        assert searched.json()["total"] == len(expected)
        assert [item["id"] for item in searched.json()["items"]] == [
            str(caregiver_id) for caregiver_id in expected
        ]

    combined = client.get("/caregivers", params={"status": "active", "q": "anna"})
    assert combined.json()["total"] == 1
    assert combined.json()["items"][0]["id"] == str(anna_bianchi.id)

    pages = [
        client.get("/caregivers", params={"page": page, "size": 2}).json() for page in (1, 2, 3)
    ]
    assert [page["total"] for page in pages] == [5, 5, 5]
    assert [len(page["items"]) for page in pages] == [2, 2, 1]
    assert len({item["id"] for page in pages for item in page["items"]}) == 5

    far_page = client.get("/caregivers", params={"page": 999_999_999_999, "size": 100})
    assert far_page.status_code == 200, far_page.text
    assert far_page.json() == {"items": [], "total": 5}

    for query in ("", "   "):
        assert client.get("/caregivers", params={"q": query}).json()["total"] == 5


def test_list_resolves_municipalities_in_two_queries(client, session, staff) -> None:
    session.add(
        Municipality(
            istat_code="036023",
            name="Modena",
            province="MO",
            region="Emilia-Romagna",
            cap="41121",
            lat=44.6471,
            lon=10.9252,
        )
    )
    session.flush()
    bologna = make_caregiver(session)
    modena = make_caregiver(session, municipality_code="036023")
    engine = get_engine()
    statements: list[str] = []

    def record_sql(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", record_sql)
    try:
        for size in (1, 2):
            statements.clear()
            response = client.get("/caregivers", params={"size": size})
            assert response.status_code == 200
            items = response.json()["items"]
            assert len(items) == size
            assert len(statements) == 2  # count and page, regardless of page size
    finally:
        event.remove(engine, "before_cursor_execute", record_sql)

    assert {item["id"]: item["municipality_name"] for item in items} == {
        str(bologna.id): "Bologna",
        str(modena.id): "Modena",
    }


def test_search_treats_like_wildcards_as_literal_text(client, session, staff) -> None:
    special = make_caregiver(session, first_name="A%na", last_name="Under_score")
    make_caregiver(session, first_name="Anna", last_name="Rossi")

    for query in ("%", "_"):
        response = client.get("/caregivers", params={"q": query})
        assert response.json()["total"] == 1
        assert response.json()["items"][0]["id"] == str(special.id)
    assert client.get("/caregivers", params={"q": "\\"}).json()["total"] == 0


def test_list_validation_errors_do_not_echo_search_text(client, session, staff, caplog) -> None:
    marker = "PrivateSearchMarker"
    requests: list[dict[str, Any]] = [
        {"q": f"{marker}\x00"},
        {"q": marker * 6},
        {"status": marker},
        {"page": marker},
        {"page": 0},
        {"size": 101},
    ]
    for params in requests:
        response = client.get("/caregivers", params=params)
        assert response.status_code == 422, response.text
        assert marker not in response.text
        assert marker not in caplog.text
        detail = response.json()["detail"]
        if isinstance(detail, list):
            assert "input" not in detail[0]


def test_detail_is_audited_without_personal_data_in_audit(client, session, staff) -> None:
    caregiver = make_caregiver(session, review_note="Synthetic private note")
    qualification = make_qualification(session, caregiver)

    response = client.get(f"/caregivers/{caregiver.id}")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["id"] == str(caregiver.id)
    assert body["email"] == caregiver.email
    assert body["municipality_name"] == "Bologna"
    assert body["qualifications"][0]["id"] == str(qualification.id)
    assert body["languages"] == [{"language": "it", "level": "fluent"}]

    logs = audit_logs(session)
    assert len(logs) == 1
    assert logs[0].action == "caregiver.viewed"
    assert logs[0].actor_user_id == staff.id
    assert logs[0].entity_type == "caregiver"
    assert logs[0].entity_id == str(caregiver.id)
    assert logs[0].details == {"status": "candidate"}
    assert caregiver.email not in str(logs[0].details)
    assert "Synthetic private note" not in str(logs[0].details)

    assert client.get(f"/caregivers/{caregiver.id}").status_code == 200
    assert len(audit_logs(session)) == 2

    missing = client.get(f"/caregivers/{uuid.uuid4()}")
    assert missing.status_code == 404
    assert len(audit_logs(session)) == 2

    admin = authenticate(session, "admin@example.org")
    assert client.get(f"/caregivers/{caregiver.id}").status_code == 200
    assert audit_logs(session)[-1].actor_user_id == admin.id


def test_all_review_endpoints_require_staff(client, session) -> None:
    caregiver = make_caregiver(session)
    qualification = make_qualification(session, caregiver)
    calls = [
        ("GET", "/caregivers", None),
        ("GET", f"/caregivers/{caregiver.id}", None),
        (
            "POST",
            f"/caregivers/{caregiver.id}/review",
            {"decision": "active", "ccnl_level": "CS"},
        ),
        (
            "POST",
            f"/caregivers/{caregiver.id}/qualifications/{qualification.id}/verify",
            None,
        ),
    ]

    for method, path, body in calls:
        assert client.request(method, path, json=body).status_code == 401

    authenticate(session, "caregiver-user@example.org")
    for method, path, body in calls:
        assert client.request(method, path, json=body).status_code == 403

    assert reload_caregiver(session, caregiver.id).status is CaregiverStatus.CANDIDATE
    session.expire_all()
    stored_qualification = session.get(Qualification, qualification.id)
    assert stored_qualification is not None
    assert stored_qualification.verified_at is None
    assert audit_logs(session) == []


def test_candidate_active_suspended_active_and_rejected(client, session, staff) -> None:
    caregiver = make_caregiver(session)
    make_qualification(session, caregiver, verified=True)

    approved = client.post(
        f"/caregivers/{caregiver.id}/review",
        json={
            "decision": "active",
            "ccnl_level": "CS",
            "note": "  Verified in person  ",
        },
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "active"
    assert approved.json()["municipality_name"] == "Bologna"
    stored = reload_caregiver(session, caregiver.id)
    assert stored.ccnl_level is CcnlLevel.CS
    assert stored.reviewed_by == staff.id
    assert stored.reviewed_at is not None
    assert stored.review_note == "Verified in person"

    suspended = client.post(
        f"/caregivers/{caregiver.id}/review",
        json={"decision": "suspended", "note": "Paused"},
    )
    assert suspended.status_code == 200, suspended.text
    stored = reload_caregiver(session, caregiver.id)
    assert stored.status is CaregiverStatus.SUSPENDED
    assert stored.ccnl_level is CcnlLevel.CS
    assert stored.review_note == "Paused"

    reactivated = client.post(
        f"/caregivers/{caregiver.id}/review",
        json={"decision": "active", "ccnl_level": "DS", "note": ""},
    )
    assert reactivated.status_code == 200, reactivated.text
    stored = reload_caregiver(session, caregiver.id)
    assert stored.status is CaregiverStatus.ACTIVE
    assert stored.ccnl_level is CcnlLevel.DS
    assert stored.review_note is None

    logs = audit_logs(session)
    assert [log.action for log in logs] == ["caregiver.reviewed"] * 3
    assert [log.details for log in logs] == [
        {"from_status": "candidate", "to_status": "active", "ccnl_level": "CS"},
        {"from_status": "active", "to_status": "suspended"},
        {"from_status": "suspended", "to_status": "active", "ccnl_level": "DS"},
    ]

    rejected = make_caregiver(session, first_name="Marco")
    response = client.post(
        f"/caregivers/{rejected.id}/review",
        json={"decision": "rejected", "note": "Not suitable"},
    )
    assert response.status_code == 200, response.text
    assert reload_caregiver(session, rejected.id).status is CaregiverStatus.REJECTED


MAIN_TYPES = {
    QualificationType.REGIONAL_FAMILY_ASSISTANT,
    QualificationType.OSS,
    QualificationType.UNI_11766,
}


@pytest.mark.parametrize("current", [CaregiverStatus.CANDIDATE, CaregiverStatus.SUSPENDED])
@pytest.mark.parametrize(
    ("qualifications", "allowed"),
    [
        pytest.param([], False, id="none"),
        *(
            pytest.param([{"type": t, "verified": True}], t in MAIN_TYPES, id=f"verified-{t}")
            for t in QualificationType
        ),
        pytest.param([{"verified": False}], False, id="unverified"),
        pytest.param([{"verified": True, "expires_in": -1}], False, id="expired-yesterday"),
        pytest.param([{"verified": True, "expires_in": 0}], True, id="expires-today"),
        pytest.param([{"verified": True, "expires_in": None}], True, id="no-expiry"),
        pytest.param(
            [{"verified": False}, {"type": QualificationType.FIRST_AID, "verified": True}],
            False,
            id="verified-and-main-on-different-titles",
        ),
        pytest.param(
            [{"verified": True, "expires_in": -1}, {"verified": True}], True, id="one-is-enough"
        ),
    ],
)
def test_activation_needs_a_valid_main_qualification(
    client, session, staff, current, qualifications, allowed
) -> None:
    caregiver = make_caregiver(session, status=current, review_note="Original note")
    today = datetime.now(ZoneInfo("Europe/Rome")).date()
    for item in qualifications:
        days = item.get("expires_in", 365)
        make_qualification(
            session,
            caregiver,
            type=item.get("type", QualificationType.OSS),
            verified=item["verified"],
            expires_on=None if days is None else today + timedelta(days=days),
        )

    profile = client.get(f"/caregivers/{caregiver.id}").json()
    assert any(q["allows_activation"] for q in profile["qualifications"]) is allowed
    response = client.post(
        f"/caregivers/{caregiver.id}/review", json={"decision": "active", "ccnl_level": "CS"}
    )

    stored = reload_caregiver(session, caregiver.id)
    reviews = [log for log in audit_logs(session) if log.action == "caregiver.reviewed"]
    if allowed:
        assert response.status_code == 200, response.text
        assert stored.status is CaregiverStatus.ACTIVE
        assert len(reviews) == 1
    else:
        assert response.status_code == 409
        assert "main qualification" in response.json()["detail"]
        assert stored.status is current
        assert stored.review_note == "Original note"
        assert reviews == []


def test_uncertified_candidate_can_be_rejected_and_active_one_suspended(
    client, session, staff
) -> None:
    for status, decision in (("candidate", "rejected"), ("active", "suspended")):
        caregiver = make_caregiver(session, status=CaregiverStatus(status))
        response = client.post(f"/caregivers/{caregiver.id}/review", json={"decision": decision})
        assert response.status_code == 200, response.text


def test_verifying_a_main_qualification_unlocks_the_approval(client, session, staff) -> None:
    caregiver = make_caregiver(session)
    qualification = make_qualification(session, caregiver)
    body = {"decision": "active", "ccnl_level": "CS"}
    assert client.post(f"/caregivers/{caregiver.id}/review", json=body).status_code == 409
    verified = client.post(f"/caregivers/{caregiver.id}/qualifications/{qualification.id}/verify")
    assert verified.json()["allows_activation"] is True
    assert client.post(f"/caregivers/{caregiver.id}/review", json=body).status_code == 200


def test_candidate_to_busy_is_a_conflict(client, session, staff) -> None:
    caregiver = make_caregiver(session)

    response = client.post(f"/caregivers/{caregiver.id}/review", json={"decision": "busy"})

    assert response.status_code == 409
    assert reload_caregiver(session, caregiver.id).status is CaregiverStatus.CANDIDATE
    assert audit_logs(session) == []


@pytest.mark.parametrize(
    ("current", "decision"),
    [
        (CaregiverStatus.CANDIDATE, CaregiverStatus.CANDIDATE),
        (CaregiverStatus.CANDIDATE, CaregiverStatus.SUSPENDED),
        (CaregiverStatus.ACTIVE, CaregiverStatus.CANDIDATE),
        (CaregiverStatus.ACTIVE, CaregiverStatus.ACTIVE),
        (CaregiverStatus.ACTIVE, CaregiverStatus.BUSY),
        (CaregiverStatus.ACTIVE, CaregiverStatus.REJECTED),
        (CaregiverStatus.BUSY, CaregiverStatus.CANDIDATE),
        (CaregiverStatus.BUSY, CaregiverStatus.ACTIVE),
        (CaregiverStatus.BUSY, CaregiverStatus.SUSPENDED),
        (CaregiverStatus.BUSY, CaregiverStatus.REJECTED),
        (CaregiverStatus.SUSPENDED, CaregiverStatus.CANDIDATE),
        (CaregiverStatus.SUSPENDED, CaregiverStatus.BUSY),
        (CaregiverStatus.SUSPENDED, CaregiverStatus.SUSPENDED),
        (CaregiverStatus.SUSPENDED, CaregiverStatus.REJECTED),
        (CaregiverStatus.REJECTED, CaregiverStatus.CANDIDATE),
        (CaregiverStatus.REJECTED, CaregiverStatus.ACTIVE),
        (CaregiverStatus.REJECTED, CaregiverStatus.BUSY),
        (CaregiverStatus.REJECTED, CaregiverStatus.SUSPENDED),
        (CaregiverStatus.REJECTED, CaregiverStatus.REJECTED),
    ],
)
def test_invalid_transitions_are_conflicts(client, session, staff, current, decision) -> None:
    reviewed_at = datetime(2026, 1, 10, tzinfo=UTC)
    caregiver = make_caregiver(
        session,
        status=current,
        ccnl_level=CcnlLevel.DS if current is not CaregiverStatus.CANDIDATE else None,
        review_note="Original note",
    )
    caregiver.reviewed_by = staff.id
    caregiver.reviewed_at = reviewed_at
    session.commit()

    body: dict[str, Any] = {"decision": decision.value, "note": "Replacement note"}
    if decision is CaregiverStatus.ACTIVE:
        body["ccnl_level"] = "CS"
    response = client.post(f"/caregivers/{caregiver.id}/review", json=body)

    assert response.status_code == 409, response.text
    stored = reload_caregiver(session, caregiver.id)
    assert stored.status is current
    assert stored.review_note == "Original note"
    assert stored.reviewed_at == reviewed_at
    assert audit_logs(session) == []


@pytest.mark.parametrize("current", [CaregiverStatus.CANDIDATE, CaregiverStatus.SUSPENDED])
def test_approving_without_ccnl_level_is_422(client, session, staff, current) -> None:
    caregiver = make_caregiver(
        session,
        status=current,
        ccnl_level=CcnlLevel.CS if current is CaregiverStatus.SUSPENDED else None,
    )

    response = client.post(f"/caregivers/{caregiver.id}/review", json={"decision": "active"})

    assert response.status_code == 422
    assert reload_caregiver(session, caregiver.id).status is current
    assert audit_logs(session) == []


@pytest.mark.parametrize(
    ("current", "decision"),
    [
        (CaregiverStatus.CANDIDATE, CaregiverStatus.REJECTED),
        (CaregiverStatus.ACTIVE, CaregiverStatus.SUSPENDED),
    ],
)
def test_ccnl_level_on_non_approval_is_422(client, session, staff, current, decision) -> None:
    caregiver = make_caregiver(
        session,
        status=current,
        ccnl_level=CcnlLevel.CS if current is CaregiverStatus.ACTIVE else None,
    )

    response = client.post(
        f"/caregivers/{caregiver.id}/review",
        json={"decision": decision.value, "ccnl_level": "DS"},
    )

    assert response.status_code == 422
    stored = reload_caregiver(session, caregiver.id)
    assert stored.status is current
    assert stored.ccnl_level is (CcnlLevel.CS if current is CaregiverStatus.ACTIVE else None)
    assert audit_logs(session) == []


def test_review_unknown_and_invalid_bodies_do_not_echo_note(client, session, staff, caplog) -> None:
    caregiver = make_caregiver(session)
    marker = "PrivateReviewMarker"

    missing = client.post(
        f"/caregivers/{uuid.uuid4()}/review",
        json={"decision": "active", "ccnl_level": "CS"},
    )
    assert missing.status_code == 404

    bodies = [
        {"ccnl_level": "CS", "note": marker},
        {"decision": marker, "note": marker},
        {"decision": "rejected", marker: marker},
        {"decision": "rejected", "note": f"{marker}\x00"},
        {"decision": "rejected", "note": marker * 106},
    ]
    for body in bodies:
        response = client.post(f"/caregivers/{caregiver.id}/review", json=body)
        assert response.status_code == 422, response.text
        assert marker not in response.text
        assert marker not in caplog.text
        assert len(response.content) < 1000

    huge = client.post(
        f"/caregivers/{caregiver.id}/review",
        json={"decision": "rejected", "note": marker * 60_000},
    )
    assert huge.status_code == 413
    assert marker not in huge.text

    assert reload_caregiver(session, caregiver.id).status is CaregiverStatus.CANDIDATE
    assert audit_logs(session) == []


def test_repeated_review_does_not_apply_twice(client, session, staff) -> None:
    caregiver = make_caregiver(session)
    make_qualification(session, caregiver, verified=True)
    body = {"decision": "active", "ccnl_level": "CS"}

    assert client.post(f"/caregivers/{caregiver.id}/review", json=body).status_code == 200
    repeated = client.post(f"/caregivers/{caregiver.id}/review", json=body)

    assert repeated.status_code == 409
    assert len(audit_logs(session)) == 1


def test_concurrent_reviews_apply_only_once(session, staff) -> None:
    caregiver = make_caregiver(session)
    make_qualification(session, caregiver, verified=True)

    def review(body: dict[str, Any]) -> int:
        with TestClient(app) as concurrent_client:
            return concurrent_client.post(
                f"/caregivers/{caregiver.id}/review", json=body
            ).status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        codes = list(
            executor.map(
                review,
                [
                    {"decision": "active", "ccnl_level": "CS"},
                    {"decision": "rejected"},
                ],
            )
        )

    assert sorted(codes) == [200, 409]
    stored = reload_caregiver(session, caregiver.id)
    assert stored.status in {CaregiverStatus.ACTIVE, CaregiverStatus.REJECTED}
    logs = audit_logs(session)
    assert len(logs) == 1
    assert logs[0].details is not None
    assert logs[0].details["to_status"] == stored.status.value


def test_verify_qualification_is_audited_and_idempotent(client, session, staff) -> None:
    caregiver = make_caregiver(session)
    qualification = make_qualification(session, caregiver)
    path = f"/caregivers/{caregiver.id}/qualifications/{qualification.id}/verify"

    response = client.post(path)
    assert response.status_code == 200, response.text
    assert response.json()["id"] == str(qualification.id)
    assert response.json()["verified_at"] is not None

    session.expire_all()
    stored = session.get(Qualification, qualification.id)
    assert stored is not None
    assert stored.verified_by == staff.id
    first_verified_at = stored.verified_at

    logs = audit_logs(session)
    assert len(logs) == 1
    assert logs[0].action == "qualification.verified"
    assert logs[0].actor_user_id == staff.id
    assert logs[0].entity_type == "qualification"
    assert logs[0].entity_id == str(qualification.id)
    assert logs[0].details == {"caregiver_id": str(caregiver.id)}

    authenticate(session, "admin@example.org")
    repeated = client.post(path)
    assert repeated.status_code == 200, repeated.text
    assert repeated.json()["verified_at"] == response.json()["verified_at"]

    session.expire_all()
    stored = session.get(Qualification, qualification.id)
    assert stored is not None
    assert stored.verified_by == staff.id
    assert stored.verified_at == first_verified_at
    assert len(audit_logs(session)) == 1


def test_verify_unknown_or_other_caregivers_qualification_is_404(client, session, staff) -> None:
    caregiver = make_caregiver(session)
    other = make_caregiver(session, first_name="Marco")
    qualification = make_qualification(session, caregiver)

    paths = [
        f"/caregivers/{uuid.uuid4()}/qualifications/{qualification.id}/verify",
        f"/caregivers/{caregiver.id}/qualifications/{uuid.uuid4()}/verify",
        f"/caregivers/{other.id}/qualifications/{qualification.id}/verify",
    ]
    for path in paths:
        assert client.post(path).status_code == 404

    with_body = client.post(
        f"/caregivers/{caregiver.id}/qualifications/{qualification.id}/verify",
        json={"unexpected": True},
    )
    assert with_body.status_code == 413

    session.expire_all()
    stored = session.get(Qualification, qualification.id)
    assert stored is not None
    assert stored.verified_at is None
    assert stored.verified_by is None
    assert audit_logs(session) == []


def test_concurrent_verification_applies_only_once(session, staff) -> None:
    caregiver = make_caregiver(session)
    qualification = make_qualification(session, caregiver)
    path = f"/caregivers/{caregiver.id}/qualifications/{qualification.id}/verify"

    def verify(_: int) -> tuple[int, str]:
        with TestClient(app) as concurrent_client:
            response = concurrent_client.post(path)
            return response.status_code, response.json()["verified_at"]

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(verify, [1, 2]))

    assert [code for code, _ in results] == [200, 200]
    assert results[0][1] == results[1][1]
    assert len(audit_logs(session)) == 1

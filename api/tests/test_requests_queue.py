"""E2 operator request queue API (docs/specs/E2-request-queue.md).

Needs PostgreSQL (DATABASE_URL): the schema comes from the Alembic migrations
and every test starts from empty tables.
"""

import os
import uuid
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event, select, text
from sqlalchemy.orm import Session

from app.auth.tokens import COOKIE as STAFF_COOKIE
from app.auth.tokens import issue_token
from app.db import get_engine
from app.families.tokens import FAMILY_COOKIE, issue_family_session
from app.main import app
from app.models import AuditLog, Base, CareRecipient, CareRequest, Municipality, Requester, User
from app.models.enums import (
    AvailabilityType,
    Diet,
    FunctionalNeed,
    Gender,
    Relationship,
    RequestStatus,
    Role,
)
from app.schemas.requests import REQUEST_GROUPS
from app.security import current_user

pytestmark = pytest.mark.db

API = Path(__file__).resolve().parents[1]
MUNICIPALITY_CODE = "037006"
NO_COUNTS = {"to_call": 0, "to_match": 0, "to_choose": 0, "waiting_family": 0, "closed": 0}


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
                    full_name="Operatore Uno",
                    role=Role.OPERATOR,
                    password_hash="x",
                    totp_enabled=True,
                ),
                User(
                    id=uuid.uuid4(),
                    email="operator2@example.org",
                    full_name="Operatore Due",
                    role=Role.OPERATOR,
                    password_hash="x",
                    totp_enabled=True,
                ),
                User(
                    id=uuid.uuid4(),
                    email="admin@example.org",
                    full_name="Admin Demo",
                    role=Role.ADMIN,
                    password_hash="x",
                    totp_enabled=True,
                ),
                User(
                    id=uuid.uuid4(),
                    email="caregiver-user@example.org",
                    full_name="Badante Demo",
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


def make_request(
    session: Session,
    *,
    status: RequestStatus = RequestStatus.SUBMITTED,
    care_type: AvailabilityType = AvailabilityType.LIVE_IN,
    created_at: datetime | None = None,
    prefers_phone_call: bool = False,
    municipality_code: str = MUNICIPALITY_CODE,
    free_text: str | None = "Preferisce ritmi tranquilli e passeggiate al mattino.",
    assigned_operator_id: uuid.UUID | None = None,
    consent_confirmed_at: datetime | None = None,
    consent_confirmed_by: uuid.UUID | None = None,
    requester_name: tuple[str, str] | None = None,
    recipient_first_name: str = "Giovanni",
) -> CareRequest:
    suffix = uuid.uuid4().hex[:8]
    now = created_at or datetime.now(UTC)
    first_name, last_name = requester_name or (f"Laura{suffix}", "Bianchi")
    requester = Requester(
        id=uuid.uuid4(),
        first_name=first_name,
        last_name=last_name,
        email=f"famiglia-{suffix}@example.org",
        phone="+39 000 1234567",
        relationship_to_recipient=Relationship.CHILD,
        prefers_phone_call=prefers_phone_call,
    )
    session.add(requester)
    session.flush()

    recipient = CareRecipient(
        id=uuid.uuid4(),
        requester_id=requester.id,
        first_name=recipient_first_name,
        birth_year=1938,
        municipality_code=municipality_code,
        functional_needs=[FunctionalNeed.PERSONAL_HYGIENE, FunctionalNeed.COOKING],
        languages=["it"],
        diet=[Diet.LOW_SALT],
        cooking_habits="Cucina tradizionale emiliana",
        religious_practices_to_respect="Messa domenicale",
        pets_at_home=True,
        smoking_ok=False,
    )
    session.add(recipient)
    session.flush()

    care_request = CareRequest(
        id=uuid.uuid4(),
        requester_id=requester.id,
        care_recipient_id=recipient.id,
        status=status,
        care_type=care_type,
        weekdays=[1, 2, 3, 4, 5, 6] if care_type is AvailabilityType.LIVE_IN else [1, 2, 3, 4, 5],
        start_time=None if care_type is AvailabilityType.LIVE_IN else time(8, 30),
        end_time=None if care_type is AvailabilityType.LIVE_IN else time(13, 30),
        start_date=date.today() + timedelta(days=14),
        end_date=None,
        private_room_available=True if care_type is AvailabilityType.LIVE_IN else None,
        needs_driver=False,
        intimate_care_gender_preference=Gender.FEMALE,
        free_text=free_text,
        consent_declared_at=now,
        consent_confirmed_at=consent_confirmed_at,
        consent_confirmed_by=consent_confirmed_by,
        assigned_operator_id=assigned_operator_id,
        created_at=now,
        updated_at=now,
    )
    session.add(care_request)
    session.commit()
    return care_request


def test_queue_endpoints_require_staff_role(client: TestClient, session: Session) -> None:
    req = make_request(session)

    # Unauthenticated -> 401
    assert client.get("/requests").status_code == 401
    assert client.get(f"/requests/{req.id}").status_code == 401
    assert client.post(f"/requests/{req.id}/consent-confirmation").status_code == 401

    # Caregiver -> 403
    authenticate(session, "caregiver-user@example.org")
    assert client.get("/requests").status_code == 403
    assert client.get(f"/requests/{req.id}").status_code == 403
    assert client.post(f"/requests/{req.id}/consent-confirmation").status_code == 403

    # Admin -> 200
    admin = authenticate(session, "admin@example.org")
    assert client.get("/requests").status_code == 200
    assert client.get(f"/requests/{req.id}").status_code == 200
    confirmed = client.post(f"/requests/{req.id}/consent-confirmation")
    assert confirmed.status_code == 200
    assert confirmed.json()["assigned_operator_id"] == str(admin.id)


def test_list_requests_empty_and_oldest_submitted_first(
    client: TestClient, session: Session, staff: User
) -> None:
    empty = client.get("/requests")
    assert empty.status_code == 200
    assert empty.headers["cache-control"] == "no-store"
    assert empty.json() == {"items": [], "total": 0, "counts": NO_COUNTS}

    base = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
    old_in_review = make_request(
        session,
        status=RequestStatus.IN_REVIEW,
        created_at=base,
        assigned_operator_id=staff.id,
        consent_confirmed_at=base + timedelta(hours=1),
        consent_confirmed_by=staff.id,
    )
    submitted_newer = make_request(
        session,
        status=RequestStatus.SUBMITTED,
        created_at=base + timedelta(days=2),
    )
    submitted_oldest = make_request(
        session,
        status=RequestStatus.SUBMITTED,
        created_at=base + timedelta(days=1),
    )
    old_closed = make_request(
        session,
        status=RequestStatus.CLOSED,
        created_at=base - timedelta(days=5),
    )

    response = client.get("/requests")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 4
    assert [item["id"] for item in body["items"]] == [
        str(submitted_oldest.id),
        str(submitted_newer.id),
        str(old_closed.id),
        str(old_in_review.id),
    ]
    assert body["items"][0]["municipality_code"] == MUNICIPALITY_CODE
    assert body["items"][3]["assigned_operator_id"] == str(staff.id)

    # The list names who asks for care: one row says who saw which requests, and no name.
    audit_row = session.scalars(select(AuditLog)).one()
    assert audit_row.action == "request.listed"
    assert audit_row.actor_user_id == staff.id
    assert audit_row.details == {
        "group": None,
        "searched": False,
        "request_ids": [item["id"] for item in body["items"]],
    }


def test_queue_resolves_names_and_call_preferences_in_constant_queries(
    client: TestClient, session: Session, staff: User
) -> None:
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
    bologna = make_request(session, prefers_phone_call=True)
    modena = make_request(session, municipality_code="036023")

    engine = get_engine()
    statements: list[str] = []

    def record_sql(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", record_sql)
    try:
        for size in (1, 2):
            statements.clear()
            response = client.get("/requests", params={"size": size})
            assert response.status_code == 200
            items = response.json()["items"]
            assert len(items) == size
            # Counts, page and audit row, regardless of page size.
            assert len(statements) == 3
    finally:
        event.remove(engine, "before_cursor_execute", record_sql)

    assert {
        item["id"]: (item["municipality_name"], item["prefers_phone_call"]) for item in items
    } == {str(bologna.id): ("Bologna", True), str(modena.id): ("Modena", False)}
    assert "@example.org" not in response.text
    assert "+39 000" not in response.text
    assert "personal_hygiene" not in response.text


def test_list_requests_filters_and_pagination(
    client: TestClient, session: Session, staff: User
) -> None:
    base = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)
    submitted = [
        make_request(
            session,
            status=RequestStatus.SUBMITTED,
            created_at=base + timedelta(hours=i),
        )
        for i in range(5)
    ]
    in_review = make_request(
        session,
        status=RequestStatus.IN_REVIEW,
        created_at=base,
        assigned_operator_id=staff.id,
        consent_confirmed_at=base,
        consent_confirmed_by=staff.id,
    )

    page1 = client.get("/requests", params={"status": "submitted", "page": 1, "size": 2})
    assert page1.status_code == 200
    assert page1.json()["total"] == 5
    assert [item["id"] for item in page1.json()["items"]] == [
        str(submitted[0].id),
        str(submitted[1].id),
    ]

    page3 = client.get("/requests", params={"status": "submitted", "page": 3, "size": 2})
    assert page3.status_code == 200
    assert page3.json()["total"] == 5
    assert [item["id"] for item in page3.json()["items"]] == [str(submitted[4].id)]

    beyond = client.get("/requests", params={"status": "submitted", "page": 4, "size": 2})
    assert beyond.status_code == 200
    assert beyond.json()["items"] == []
    assert beyond.json()["total"] == 5

    huge_page = client.get("/requests", params={"page": 999_999_999_999_999_999_999, "size": 25})
    assert huge_page.status_code == 200
    assert huge_page.json()["items"] == []
    assert huge_page.json()["total"] == 6

    only_review = client.get("/requests", params={"status": "in_review"})
    assert only_review.status_code == 200
    assert only_review.json()["total"] == 1
    assert only_review.json()["items"][0]["id"] == str(in_review.id)


def test_groups_and_counts_match_the_statuses_oldest_first(
    client: TestClient, session: Session, staff: User
) -> None:
    assert sorted(s for members in REQUEST_GROUPS.values() for s in members) == sorted(
        RequestStatus
    )
    base = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)
    ids: dict[RequestStatus, list[str]] = {}
    # Two per status, the newer one first.
    for hours, status in enumerate(RequestStatus):
        ids[status] = [
            str(make_request(session, status=status, created_at=base + timedelta(hours=h)).id)
            for h in (100 - hours, hours)
        ][::-1]

    for group, members in REQUEST_GROUPS.items():
        response = client.get("/requests", params={"group": group.value})
        assert response.status_code == 200
        body = response.json()
        assert body["counts"] == {
            "to_call": 2,
            "to_match": 4,
            "to_choose": 2,
            "waiting_family": 2,
            "closed": 6,
        }
        assert body["total"] == body["counts"][group.value]
        assert {item["id"] for item in body["items"]} == {i for m in members for i in ids[m]}
        created = [item["created_at"] for item in body["items"]]
        assert created == sorted(created)

    mixed = client.get("/requests", params={"group": "to_call", "status": "closed"}).json()
    assert (mixed["items"], mixed["total"]) == ([], 0)


def test_search_by_name_or_municipality(client: TestClient, session: Session, staff: User) -> None:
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
    gloria = make_request(
        session, requester_name=("Gloria", "Volta"), recipient_first_name="Giancarlo"
    )
    rita = make_request(
        session,
        requester_name=("Rita", "Fabbri"),
        municipality_code="036023",
        status=RequestStatus.PROPOSED,
    )

    def search(q: str, **params: str) -> list[str]:
        body = client.get("/requests", params={"q": q, **params}).json()
        assert body["total"] == len(body["items"])
        return [item["id"] for item in body["items"]]

    for q in ("gloria", "VOLTA", "Volta Gloria", " gloria  volta ", "gianc", "volta bologna"):
        assert search(q) == [str(gloria.id)], q
    assert search("modena") == [str(rita.id)]
    assert search("rita bologna") == []
    # LIKE wildcards are plain characters.
    assert search("%") == search("_") == []
    assert search("  ") == [str(gloria.id), str(rita.id)]

    # The counts follow the search, whatever group is open.
    body = client.get("/requests", params={"q": "rita", "group": "to_call"}).json()
    assert (body["items"], body["total"]) == ([], 0)
    assert body["counts"] == {**NO_COUNTS, "to_choose": 1}

    item = client.get("/requests", params={"q": "gloria"}).json()["items"][0]
    assert item["requester_name"] == "Gloria Volta"
    assert item["care_recipient_first_name"] == "Giancarlo"
    assert item["start_date"] == gloria.start_date.isoformat()

    session.expire_all()
    details = [row.details for row in session.scalars(select(AuditLog)) if row.details]
    assert any(d["searched"] for d in details)
    assert "gloria" not in str(details).lower()


def test_list_requests_validation_does_not_echo_input(
    client: TestClient, session: Session, staff: User
) -> None:
    secret = "sensitive-name-123"
    r = client.get("/requests", params={"status": secret})
    assert r.status_code == 422
    assert secret not in r.text
    assert "input" not in r.json()["detail"][0]

    for params in (
        {"page": 0},
        {"size": 0},
        {"size": 101},
        {"page": "not-an-int"},
        {"group": secret},
        {"q": "x" * 81},
        {"q": "Gloria\x00"},
    ):
        resp = client.get("/requests", params=params)
        assert resp.status_code == 422
        assert "input" not in resp.json()["detail"][0]

    # Reject unexpected body on GET /requests
    with_body = client.request("GET", "/requests", content=b"{}")
    assert with_body.status_code == 413


def test_get_request_returns_detail_and_writes_audit_without_pii(
    client: TestClient, session: Session, staff: User
) -> None:
    req = make_request(
        session,
        care_type=AvailabilityType.DAY,
        prefers_phone_call=True,
        free_text="Signora Maria preferisce chi parla lentamente.",
    )

    response = client.get(f"/requests/{req.id}")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["id"] == str(req.id)
    assert body["status"] == "submitted"
    assert body["care_type"] == "day"
    assert body["requester"]["prefers_phone_call"] is True
    assert body["requester"]["email"].endswith("@example.org")
    assert body["care_recipient"]["municipality_code"] == MUNICIPALITY_CODE
    assert body["municipality_name"] == "Bologna"
    assert body["care_recipient"]["functional_needs"] == ["personal_hygiene", "cooking"]
    assert body["schedule"] == {
        "weekdays": [1, 2, 3, 4, 5],
        "start_time": "08:30:00",
        "end_time": "13:30:00",
    }
    assert body["free_text"] == "Signora Maria preferisce chi parla lentamente."
    assert body["consent_confirmed_at"] is None

    session.expire_all()
    logs = session.scalars(select(AuditLog).where(AuditLog.action == "request.viewed")).all()
    assert len(logs) == 1
    entry = logs[0]
    assert entry.actor_user_id == staff.id
    assert entry.actor_kind == "user"
    assert entry.entity_type == "care_request"
    assert entry.entity_id == str(req.id)
    assert entry.details == {"status": "submitted"}
    # No health data, free text or contact data in audit details.
    serialized = str(entry.details)
    assert "Maria" not in serialized
    assert "example.org" not in serialized
    assert "personal_hygiene" not in serialized

    # Second view appends a second audit row.
    assert client.get(f"/requests/{req.id}").status_code == 200
    session.expire_all()
    assert (
        len(session.scalars(select(AuditLog).where(AuditLog.action == "request.viewed")).all()) == 2
    )


def test_get_request_404_and_invalid_id(
    client: TestClient, session: Session, staff: User, caplog: pytest.LogCaptureFixture
) -> None:
    missing_id = uuid.uuid4()
    resp = client.get(f"/requests/{missing_id}")
    assert resp.status_code == 404
    session.expire_all()
    assert session.scalars(select(AuditLog)).all() == []

    bad = "maria.rossi@example.org"
    invalid = client.get(f"/requests/{bad}")
    assert invalid.status_code == 422
    assert bad not in invalid.text
    assert "input" not in invalid.json()["detail"][0]
    assert bad not in caplog.text

    with_body = client.request("GET", f"/requests/{missing_id}", content=b"x")
    assert with_body.status_code == 413


def test_confirm_consent_transitions_submitted_to_in_review(
    client: TestClient, session: Session, staff: User
) -> None:
    req = make_request(session, status=RequestStatus.SUBMITTED, prefers_phone_call=True)
    before = datetime.now(UTC)

    resp = client.post(f"/requests/{req.id}/consent-confirmation")
    assert resp.status_code == 200
    assert resp.headers["cache-control"] == "no-store"
    body = resp.json()
    assert body["id"] == str(req.id)
    assert body["status"] == "in_review"
    assert body["assigned_operator_id"] == str(staff.id)
    assert body["municipality_code"] == MUNICIPALITY_CODE
    assert body["municipality_name"] == "Bologna"
    assert body["prefers_phone_call"] is True

    session.expire_all()
    updated = session.get(CareRequest, req.id)
    assert updated is not None
    assert updated.status is RequestStatus.IN_REVIEW
    assert updated.assigned_operator_id == staff.id
    assert updated.consent_confirmed_by == staff.id
    assert updated.consent_confirmed_at is not None
    assert updated.consent_confirmed_at >= before

    logs = session.scalars(
        select(AuditLog).where(AuditLog.action == "request.consent_confirmed")
    ).all()
    assert len(logs) == 1
    assert logs[0].actor_user_id == staff.id
    assert logs[0].entity_type == "care_request"
    assert logs[0].entity_id == str(req.id)
    assert logs[0].details == {"from_status": "submitted", "to_status": "in_review"}

    # Repeating consent confirmation fails with 409 and preserves original fields.
    second_operator = authenticate(session, "operator2@example.org")
    again = client.post(f"/requests/{req.id}/consent-confirmation")
    assert again.status_code == 409
    assert second_operator.id != staff.id

    session.expire_all()
    unchanged = session.get(CareRequest, req.id)
    assert unchanged is not None
    assert unchanged.assigned_operator_id == staff.id
    assert unchanged.consent_confirmed_by == staff.id
    assert (
        len(
            session.scalars(
                select(AuditLog).where(AuditLog.action == "request.consent_confirmed")
            ).all()
        )
        == 1
    )


@pytest.mark.parametrize(
    "status_value",
    [s for s in RequestStatus if s is not RequestStatus.SUBMITTED],
)
def test_confirm_consent_rejects_every_non_submitted_status(
    client: TestClient, session: Session, staff: User, status_value: RequestStatus
) -> None:
    req = make_request(session, status=status_value)

    resp = client.post(f"/requests/{req.id}/consent-confirmation")
    assert resp.status_code == 409

    session.expire_all()
    stored = session.get(CareRequest, req.id)
    assert stored is not None
    assert stored.status is status_value
    assert stored.consent_confirmed_at is None
    assert stored.consent_confirmed_by is None
    assert stored.assigned_operator_id is None
    assert session.scalars(select(AuditLog)).all() == []


def test_confirm_consent_404_and_body_rejected(
    client: TestClient, session: Session, staff: User
) -> None:
    missing = uuid.uuid4()
    assert client.post(f"/requests/{missing}/consent-confirmation").status_code == 404

    req = make_request(session, status=RequestStatus.SUBMITTED)
    with_body = client.post(f"/requests/{req.id}/consent-confirmation", json={"note": "extra"})
    assert with_body.status_code == 413

    session.expire_all()
    stored = session.get(CareRequest, req.id)
    assert stored is not None
    assert stored.status is RequestStatus.SUBMITTED


def test_confirm_consent_concurrent_requests_succeed_once(session: Session) -> None:
    req = make_request(session, status=RequestStatus.SUBMITTED)
    op1 = session.scalar(select(User).where(User.email == "operator@example.org"))
    op2 = session.scalar(select(User).where(User.email == "operator2@example.org"))
    assert op1 is not None and op2 is not None
    tokens = [
        issue_token(op1, 1, "session"),
        issue_token(op2, 2, "session"),
        issue_token(op1, 3, "session"),
        issue_token(op2, 4, "session"),
    ]

    def confirm(token: str) -> tuple[int, str | None]:
        with TestClient(app) as local_client:
            local_client.cookies.set(STAFF_COOKIE, token)
            resp = local_client.post(f"/requests/{req.id}/consent-confirmation")
            assigned = resp.json().get("assigned_operator_id") if resp.status_code == 200 else None
            return resp.status_code, assigned

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(confirm, tokens))

    statuses = sorted(code for code, _ in results)
    assert statuses == [200, 409, 409, 409]
    winner_ids = [assigned for code, assigned in results if code == 200]
    assert len(winner_ids) == 1 and winner_ids[0] in {str(op1.id), str(op2.id)}

    session.expire_all()
    stored = session.get(CareRequest, req.id)
    assert stored is not None
    assert stored.status is RequestStatus.IN_REVIEW
    assert str(stored.assigned_operator_id) == winner_ids[0]
    assert str(stored.consent_confirmed_by) == winner_ids[0]
    logs = session.scalars(
        select(AuditLog).where(AuditLog.action == "request.consent_confirmed")
    ).all()
    assert len(logs) == 1
    assert str(logs[0].actor_user_id) == winner_ids[0]


def test_family_cookie_and_pending_totp_cannot_access_queue(
    client: TestClient, session: Session
) -> None:
    req = make_request(session, status=RequestStatus.SUBMITTED)
    family_token, _ = issue_family_session(req.id)

    client.cookies.set(FAMILY_COOKIE, family_token)
    assert client.get("/requests").status_code == 401
    assert client.get(f"/requests/{req.id}").status_code == 401
    assert client.post(f"/requests/{req.id}/consent-confirmation").status_code == 401
    client.cookies.clear()

    pending_user = User(
        id=uuid.uuid4(),
        email="pending-op@example.org",
        full_name="Pending Op",
        role=Role.OPERATOR,
        password_hash="x",
        totp_enabled=False,
    )
    session.add(pending_user)
    session.commit()
    client.cookies.set(STAFF_COOKIE, issue_token(pending_user, 1, "totp_pending"))
    assert client.get("/requests").status_code == 403
    assert client.get(f"/requests/{req.id}").status_code == 403
    assert client.post(f"/requests/{req.id}/consent-confirmation").status_code == 403
    client.cookies.clear()


def test_nul_character_in_query_does_not_500_or_echo(
    client: TestClient, session: Session, staff: User
) -> None:
    resp = client.get("/requests", params={"status": "submitted\x00evil"})
    assert resp.status_code == 422
    assert "evil" not in resp.text
    assert "input" not in resp.json()["detail"][0]

"""B1 caregiver application API (docs/specs/B1-caregiver-application-api.md).

Needs PostgreSQL (DATABASE_URL), like tests/test_db.py: the schema comes from
the Alembic migrations, municipalities are seeded from the demo CSV, and every
test starts from empty tables.
"""

import copy
import csv
import json
import os
import uuid
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, select, text
from sqlalchemy.orm import Session

from app.main import app
from app.models import AuditLog, Base, Caregiver, Municipality, User
from app.models.enums import CaregiverStatus, Role
from app.routers import caregivers as caregivers_router
from app.security import current_user

pytestmark = pytest.mark.db

API = Path(__file__).resolve().parents[1]
ROOT = API.parent
APPLICATIONS: list[dict[str, Any]] = [
    row["application"]
    for row in json.loads((ROOT / "fixtures" / "caregivers.json").read_text(encoding="utf-8"))
]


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
        with (API / "app" / "data" / "municipalities_demo.csv").open(
            newline="", encoding="utf-8"
        ) as handle:
            session.add_all(
                Municipality(
                    istat_code=row["istat_code"],
                    name=row["name"],
                    province=row["province"],
                    region=row["region"],
                    cap=row["cap"],
                    lat=float(row["lat"]),
                    lon=float(row["lon"]),
                )
                for row in csv.DictReader(handle)
            )
        session.commit()
        yield session


@pytest.fixture(autouse=True)
def clear_application_limiter() -> Iterator[None]:
    caregivers_router.application_limiter.clear()
    yield
    caregivers_router.application_limiter.clear()


@pytest.fixture(autouse=True)
def clear_dependency_overrides() -> Iterator[None]:
    yield
    app.dependency_overrides.clear()


def payload(index: int = 0, **changes: Any) -> dict[str, Any]:
    body = copy.deepcopy(APPLICATIONS[index])
    body.update(changes)
    return body


def authenticate_as(session: Session, email: str) -> User:
    session.expire_all()
    stored = session.scalar(select(User).where(User.email == email))
    assert stored is not None
    user = User(
        id=stored.id,
        email=stored.email,
        full_name=stored.full_name,
        role=stored.role,
        password_hash="x",
    )
    app.dependency_overrides[current_user] = lambda: user
    return user


def years_ago(years: int) -> str:
    today = date.today()
    try:
        return today.replace(year=today.year - years).isoformat()
    except ValueError:  # 29 February
        return today.replace(year=today.year - years, day=28).isoformat()


@pytest.mark.parametrize(
    "application",
    APPLICATIONS[:20],
    ids=[application["email"] for application in APPLICATIONS[:20]],
)
def test_fixture_application_is_accepted(client, session, application) -> None:
    response = client.post("/caregivers/applications", json=application)

    assert response.status_code == 201, response.text
    body = response.json()
    assert uuid.UUID(body["id"])
    assert body["first_name"] == application["first_name"]
    assert body["last_name"] == application["last_name"]
    assert body["municipality_code"] == application["municipality_code"]
    assert (
        body["municipality_name"]
        == session.get(Municipality, application["municipality_code"]).name
    )
    assert body["status"] == CaregiverStatus.CANDIDATE
    assert body["created_at"]


@pytest.mark.parametrize("mode", ["false", "missing"])
def test_missing_privacy_is_rejected(client, session, mode) -> None:
    body = payload()
    if mode == "false":
        body["privacy_accepted"] = False
    else:
        del body["privacy_accepted"]

    response = client.post("/caregivers/applications", json=body)

    assert response.status_code == 422
    assert session.scalar(select(User.id)) is None
    assert session.scalar(select(Caregiver.id)) is None


def test_municipality_name_is_response_only(client, session) -> None:
    response = client.post("/caregivers/applications", json=payload(municipality_name="Modena"))
    assert response.status_code == 422
    assert "Modena" not in response.text


def test_unknown_municipality_is_rejected(client, session) -> None:
    response = client.post("/caregivers/applications", json=payload(municipality_code="999999"))

    assert response.status_code == 422


def test_minor_is_rejected(client, session) -> None:
    response = client.post("/caregivers/applications", json=payload(birth_date=years_ago(17)))

    assert response.status_code == 422


def test_exactly_eighteen_is_accepted(client, session) -> None:
    response = client.post("/caregivers/applications", json=payload(birth_date=years_ago(18)))

    assert response.status_code == 201, response.text


def test_duplicate_email_is_a_conflict(client, session) -> None:
    assert client.post("/caregivers/applications", json=payload()).status_code == 201

    duplicate = client.post("/caregivers/applications", json=payload())
    assert duplicate.status_code == 409

    upper_case = client.post(
        "/caregivers/applications", json=payload(email=payload()["email"].upper())
    )
    assert upper_case.status_code == 409


def test_extra_field_is_rejected(client, session) -> None:
    body = payload()
    body["nationality"] = "example"

    response = client.post("/caregivers/applications", json=body)

    assert response.status_code == 422


def test_application_creates_user_caregiver_and_audit_log(client, session) -> None:
    body = payload()
    response = client.post("/caregivers/applications", json=body)
    assert response.status_code == 201, response.text

    session.expire_all()
    user = session.scalar(select(User).where(User.email == body["email"]))
    assert user is not None
    assert user.role is Role.CAREGIVER
    assert user.password_hash.startswith("$argon2")
    assert user.password_hash != body["password"]
    assert PasswordHasher().verify(user.password_hash, body["password"])

    caregiver = session.scalar(select(Caregiver).where(Caregiver.email == body["email"]))
    assert caregiver is not None
    assert caregiver.user_id == user.id
    assert caregiver.status is CaregiverStatus.CANDIDATE
    assert str(caregiver.id) == response.json()["id"]

    audit = session.scalars(select(AuditLog)).all()
    assert len(audit) == 1
    assert audit[0].action == "caregiver.applied"
    assert audit[0].actor_user_id == user.id
    assert audit[0].entity_type == "caregiver"
    assert audit[0].entity_id == str(caregiver.id)


def test_application_audit_row_records_the_client_ip(session) -> None:
    # #47: the application row carries the client IP, like the family rows.
    with TestClient(app, client=("198.51.100.7", 5000)) as peer:
        assert peer.post("/caregivers/applications", json=payload()).status_code == 201
    session.expire_all()
    row = session.scalars(
        select(AuditLog).where(AuditLog.action == "caregiver.applied").order_by(AuditLog.id.desc())
    ).first()
    assert row is not None
    assert str(row.ip) == "198.51.100.7"


@pytest.mark.parametrize(
    "availability",
    [
        {
            "type": "live_in",
            "schedule": {"weekdays": [1, 2, 3], "start_time": None, "end_time": "18:00"},
            "period": {"start": "2027-03-01"},
        },
        {
            "type": "day",
            "schedule": {"weekdays": [1, 2, 3], "start_time": "08:00", "end_time": None},
            "period": {"start": "2027-03-01"},
        },
        {
            "type": "day",
            "schedule": {"weekdays": [1, 2, 3], "start_time": "08:00", "end_time": "14:00"},
            "period": {"start": "2027-03-01", "end": "2027-02-01"},
        },
        {
            "type": "day",
            "schedule": {"weekdays": [1, 2, 3], "start_time": "08:00", "end_time": "14:00"},
            "period": {"start": "2027-03-01"},
            "min_weeks": 4,
            "max_weeks": 2,
        },
    ],
    ids=["live-in-with-end-time", "day-without-end-time", "period-reversed", "weeks-reversed"],
)
def test_invalid_availability_is_rejected(client, session, availability) -> None:
    response = client.post("/caregivers/applications", json=payload(availabilities=[availability]))

    assert response.status_code == 422


@pytest.mark.parametrize("field", ["languages", "skills"])
def test_duplicate_language_or_skill_is_rejected(client, session, field) -> None:
    body = payload()
    body[field] = [*body[field], body[field][0]]

    response = client.post("/caregivers/applications", json=body)

    assert response.status_code == 422


def test_caregiver_reads_own_profile_and_replaces_availabilities(client, session) -> None:
    first = payload(0)
    second = payload(1)
    first_id = client.post("/caregivers/applications", json=first).json()["id"]
    second_id = client.post("/caregivers/applications", json=second).json()["id"]

    authenticate_as(session, first["email"])
    profile = client.get("/caregivers/me")
    assert profile.status_code == 200, profile.text
    assert profile.json()["id"] == first_id
    assert profile.json()["email"] == first["email"]
    assert (
        profile.json()["municipality_name"]
        == session.get(Municipality, first["municipality_code"]).name
    )
    assert len(profile.json()["availabilities"]) == 1

    replacement = [
        {
            "type": "day",
            "schedule": {
                "weekdays": [1, 2, 3, 4, 5],
                "start_time": "08:00",
                "end_time": "14:00",
            },
            "period": {"start": "2027-03-01", "end": "2027-06-30"},
            "min_weeks": 2,
            "max_weeks": 12,
        },
        {
            "type": "live_in",
            "schedule": {"weekdays": [6, 7], "start_time": None, "end_time": None},
            "period": {"start": "2027-03-01"},
        },
    ]
    replaced = client.put("/caregivers/me/availabilities", json=replacement)
    assert replaced.status_code == 200, replaced.text
    assert [item["type"] for item in replaced.json()] == ["day", "live_in"]
    assert replaced.json()[0]["schedule"]["start_time"] == "08:00:00"
    assert replaced.json()[0]["min_weeks"] == 2
    assert replaced.json()[0]["max_weeks"] == 12

    profile = client.get("/caregivers/me")
    assert [item["type"] for item in profile.json()["availabilities"]] == ["day", "live_in"]

    # Another caregiver only ever sees and changes their own profile.
    authenticate_as(session, second["email"])
    other = client.get("/caregivers/me")
    assert other.status_code == 200, other.text
    assert other.json()["id"] == second_id
    assert other.json()["id"] != first_id

    night = [
        {
            "type": "night",
            "schedule": {"weekdays": [1, 2], "start_time": "22:00", "end_time": "06:00"},
            "period": {"start": "2027-03-01"},
        }
    ]
    assert client.put("/caregivers/me/availabilities", json=night).status_code == 200
    assert [item["type"] for item in client.get("/caregivers/me").json()["availabilities"]] == [
        "night"
    ]

    authenticate_as(session, first["email"])
    unchanged = client.get("/caregivers/me")
    assert [item["type"] for item in unchanged.json()["availabilities"]] == ["day", "live_in"]


def test_invalid_availability_replacement_keeps_the_saved_list(client, session) -> None:
    body = payload()
    assert client.post("/caregivers/applications", json=body).status_code == 201
    authenticate_as(session, body["email"])
    before = client.get("/caregivers/me").json()["availabilities"]

    invalid = [
        {
            "type": "live_in",
            "schedule": {"weekdays": [1], "start_time": None, "end_time": "18:00"},
            "period": {"start": "2027-03-01"},
        }
    ]
    response = client.put("/caregivers/me/availabilities", json=invalid)

    assert response.status_code == 422
    assert client.get("/caregivers/me").json()["availabilities"] == before


def test_own_profile_requires_authentication(client, session) -> None:
    assert client.get("/caregivers/me").status_code == 401
    assert client.put("/caregivers/me/availabilities", json=[]).status_code == 401


def test_own_profile_rejects_staff(client, session, as_role) -> None:
    as_role(Role.OPERATOR)

    assert client.get("/caregivers/me").status_code == 403


def test_caregiver_without_profile_gets_404(client, session) -> None:
    user = User(
        id=uuid.uuid4(),
        email="orphan@example.org",
        full_name="Orphan",
        role=Role.CAREGIVER,
        password_hash="x",
    )
    app.dependency_overrides[current_user] = lambda: user

    assert client.get("/caregivers/me").status_code == 404
    assert client.put("/caregivers/me/availabilities", json=[]).status_code == 404


def test_application_records_privacy_acceptance_time(client, session) -> None:
    response = client.post("/caregivers/applications", json=payload())
    assert response.status_code == 201
    caregiver = session.scalar(select(Caregiver))
    assert caregiver is not None and caregiver.privacy_accepted_at is not None


def test_applications_are_rate_limited_per_ip(client, session) -> None:
    codes = []
    for i in range(11):
        body = payload(email=f"limite{i}@example.org")
        codes.append(client.post("/caregivers/applications", json=body).status_code)
    assert codes[:10] == [201] * 10
    assert codes[10] == 429


@pytest.mark.parametrize(
    "changes",
    [
        {"first_name": "A\x00b"},
        {"cooking_styles": ["emiliana\x00"]},
        {"cooking_styles": ["x" * 41]},
        {"qualifications": [{"type": "oss", "issuer": "x" * 201, "issued_on": "2020-01-01"}]},
        {
            "qualifications": [
                {"type": "oss", "issuer": "x", "title": "x" * 201, "issued_on": "2020-01-01"}
            ]
        },
    ],
    ids=["nul", "nul-in-list", "long-style", "long-issuer", "long-title"],
)
def test_text_the_database_cannot_store_is_rejected(client, session, changes) -> None:
    response = client.post("/caregivers/applications", json=payload(**changes))

    assert response.status_code == 422, response.text
    assert session.scalar(select(User.id)) is None


@pytest.mark.parametrize("start", [None, "12:00"], ids=["missing-start", "start-equals-end"])
def test_day_availability_needs_a_real_time_window(client, session, start) -> None:
    availability = {
        "type": "day",
        "schedule": {"weekdays": [1], "start_time": start, "end_time": "12:00"},
        "period": {"start": "2027-03-01"},
    }
    response = client.post("/caregivers/applications", json=payload(availabilities=[availability]))

    assert response.status_code == 422, response.text


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (["first_name"], "   "),
        (["last_name"], "\t\u00a0"),
        (["password"], "p" * 129),
        (["qualifications", 0, "issuer"], "x" * 201),
        (["qualifications", 0, "title"], "x" * 201),
        (["qualifications", 0, "expires_on"], "2001-01-01"),
        (["cooking_styles", 1], "x" * 41),
        (["availabilities", 0, "schedule", "weekdays"], [1, 2, 1]),
    ],
)
def test_application_reports_invalid_field(client, session, path, value) -> None:
    body = payload()
    target = body
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    response = client.post("/caregivers/applications", json=body)
    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert error["loc"] == ["body", *path]
    assert "input" not in error
    assert session.scalar(select(User.id)) is None


def test_application_at_limits_can_log_in(client, session) -> None:
    body = payload(password="p" * 128, cooking_styles=["è" * 40])
    qualification = body["qualifications"][0]
    qualification.update(issuer="a" * 200, title="t" * 200, expires_on=qualification["issued_on"])
    assert client.post("/caregivers/applications", json=body).status_code == 201
    credentials = {"email": body["email"], "password": body["password"]}
    assert client.post("/auth/login", json=credentials).status_code == 200


def test_duplicate_weekdays_cannot_replace_availability(client, session) -> None:
    body = payload()
    assert client.post("/caregivers/applications", json=body).status_code == 201
    authenticate_as(session, body["email"])
    before = client.get("/caregivers/me").json()["availabilities"]
    body["availabilities"][0]["schedule"]["weekdays"] = [1, 1, 1]
    result = client.put("/caregivers/me/availabilities", json=body["availabilities"])
    assert result.status_code == 422
    assert result.json()["detail"][0]["loc"] == ["body", 0, "schedule", "weekdays"]
    assert client.get("/caregivers/me").json()["availabilities"] == before


def test_legacy_profile_remains_readable(client, session) -> None:
    body = payload()
    assert client.post("/caregivers/applications", json=body).status_code == 201
    user = authenticate_as(session, body["email"])
    profile = session.scalars(select(Caregiver).where(Caregiver.user_id == user.id)).one()
    profile.availabilities[0].weekdays = [3, 1, 3]
    profile.qualifications[0].expires_on = date(2001, 1, 1)
    session.commit()

    response = client.get("/caregivers/me")
    assert response.status_code == 200
    assert response.json()["availabilities"][0]["schedule"]["weekdays"] == [3, 1]
    assert any(q["expires_on"] == "2001-01-01" for q in response.json()["qualifications"])


def test_address_is_stored_and_shown_to_the_caregiver(client, session) -> None:
    address = {
        "street": "Via Emilia Est",
        "house_number": "100",
        "postal_code": "41121",
        "lat": 44.6405,
        "lon": 10.9405,
    }
    body = payload(municipality_code="036023", address=address)
    assert client.post("/caregivers/applications", json=body).status_code == 201
    authenticate_as(session, body["email"])
    assert client.get("/caregivers/me").json()["address"] == address


def test_address_in_another_town_is_rejected(client, session) -> None:
    address = {"street": "Via Emilia Est", "lat": 41.9, "lon": 12.5}
    body = payload(municipality_code="036023", address=address)
    response = client.post("/caregivers/applications", json=body)
    assert response.status_code == 422
    assert response.json()["detail"] == "address is not in the municipality"

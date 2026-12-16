"""`/admin/users` with real logins, cookies and PostgreSQL."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_engine
from app.main import app
from app.models import AuditLog, User
from app.models.enums import Role

pytestmark = pytest.mark.db
PASSWORD = "synthetic-password"
NEW_PASSWORD = "operator-password-1"


@pytest.fixture(scope="module", autouse=True)
def migrated() -> None:
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture
def db() -> Iterator[Session]:
    with Session(get_engine(), expire_on_commit=False) as session:
        yield session


def make_account(db: Session, role: Role) -> User:
    account = User(
        email=f"{uuid4()}@example.org",
        full_name="Test Account",
        password_hash=PasswordHasher().hash(PASSWORD),
        role=role,
    )
    db.add(account)
    db.commit()
    return account


def browser() -> TestClient:
    return TestClient(app, base_url="https://testserver")


def logged_in(email: str, password: str = PASSWORD) -> TestClient:
    client = browser()
    result = client.post("/auth/login", json={"email": email, "password": password})
    assert result.status_code == 200
    if result.json()["requires_totp"]:  # staff 2FA (A2): enrol like a first login
        import pyotp

        uri = client.post("/auth/totp/setup").json()["otpauth_uri"]
        code = pyotp.parse_uri(uri).now()
        token = result.json()["challenge_token"]
        verified = client.post("/auth/totp/verify", json={"challenge_token": token, "code": code})
        assert verified.status_code == 204
    return client


@pytest.fixture
def admin(db) -> TestClient:
    return logged_in(make_account(db, Role.ADMIN).email)


def new_user(**overrides) -> dict:
    body = {
        "email": f"{uuid4()}@example.org",
        "full_name": "Nuova Operatrice",
        "role": "operator",
        "password": NEW_PASSWORD,
    }
    return body | overrides


def test_admin_creates_an_operator_who_can_log_in(admin):
    body = new_user()
    created = admin.post("/admin/users", json=body)
    assert created.status_code == 201
    data = created.json()
    assert data["email"] == body["email"]
    assert data["full_name"] == body["full_name"]
    assert data["role"] == "operator"
    assert data["is_active"] is True
    assert data["totp_enabled"] is False
    assert set(data) == {"id", "email", "full_name", "role", "is_active", "totp_enabled"}

    operator = logged_in(body["email"], NEW_PASSWORD)
    me = operator.get("/auth/me").json()
    assert (me["id"], me["role"]) == (data["id"], "operator")
    wrong = browser().post("/auth/login", json={"email": body["email"], "password": "x" * 14})
    assert wrong.status_code == 401


def test_new_account_is_listed(admin):
    body = new_user()
    created = admin.post("/admin/users", json=body).json()
    listed = admin.get("/admin/users")
    assert listed.status_code == 200
    assert created in listed.json()


def test_list_has_staff_only_and_no_secrets(admin, db):
    caregiver = make_account(db, Role.CAREGIVER)
    response = admin.get("/admin/users")
    assert str(caregiver.id) not in response.text
    assert "password" not in response.text
    assert "totp_secret" not in response.text
    assert {user["role"] for user in response.json()} <= {"admin", "operator"}


def test_duplicate_email_is_409_and_does_not_change_the_first_account(admin, db):
    body = new_user()
    first = admin.post("/admin/users", json=body)
    assert first.status_code == 201
    again = admin.post("/admin/users", json=body | {"full_name": "Altra", "password": "x" * 14})
    assert again.status_code == 409
    assert (
        db.scalars(select(User).where(User.email == body["email"])).one().full_name
        == (body["full_name"])
    )
    # The 409 must not leak anything but the fact itself.
    assert body["email"] not in again.text


def test_duplicate_email_ignores_case(admin, db):
    body = new_user(email=f"Mixed.{uuid4().hex}@Example.org")
    assert admin.post("/admin/users", json=body).status_code == 201
    stored = db.scalars(select(User).where(func.lower(User.email) == body["email"].lower())).one()
    assert stored.email == body["email"].lower()
    assert admin.post("/admin/users", json=body | {"email": body["email"].upper()}).status_code == (
        409
    )
    login = browser().post("/auth/login", json={"email": body["email"], "password": NEW_PASSWORD})
    assert login.status_code == 200


def test_duplicate_of_an_existing_staff_account_is_409(admin, db):
    existing = make_account(db, Role.OPERATOR)
    assert admin.post("/admin/users", json=new_user(email=existing.email)).status_code == 409


def test_concurrent_creations_of_one_email_make_one_account(admin, db):
    body = new_user()

    def create(address: str) -> int:
        return admin_client.post("/admin/users", json=body | {"email": address}).status_code

    admin_client = admin
    local, _, domain = body["email"].partition("@")
    addresses = [body["email"], f"{local.upper()}@{domain}"] * 3
    with ThreadPoolExecutor(6) as pool:
        statuses = sorted(pool.map(create, addresses))
    assert statuses == [201, 409, 409, 409, 409, 409]
    assert (
        db.scalar(
            select(func.count()).select_from(User).where(func.lower(User.email) == body["email"])
        )
        == 1
    )


@pytest.mark.parametrize("role", [Role.OPERATOR, Role.CAREGIVER])
def test_other_roles_get_403(db, role):
    client = logged_in(make_account(db, role).email)
    before = db.scalar(select(func.count()).select_from(User))
    assert client.get("/admin/users").status_code == 403
    assert client.get("/admin/audit").status_code == 403
    response = client.post("/admin/users", json=new_user())
    assert response.status_code == 403
    assert db.scalar(select(func.count()).select_from(User)) == before


def test_without_a_session_the_answer_is_401():
    client = TestClient(app)
    assert client.get("/admin/users").status_code == 401
    assert client.post("/admin/users", json=new_user()).status_code == 401
    assert client.get("/admin/audit").status_code == 401


def test_creating_a_user_writes_an_audit_entry_without_the_password(admin, db):
    body = new_user(password="very-secret-passphrase")
    data = admin.post("/admin/users", json=body).json()
    row = db.scalars(select(AuditLog).where(AuditLog.entity_id == data["id"])).one()
    assert row.action == "admin.user_created"
    assert row.entity_type == "user"
    assert row.actor_kind == "user"
    assert row.actor_user_id is not None and row.actor_user_id != data["id"]
    assert row.details == {"role": "operator"}
    stored = str(row.__dict__)
    for secret in ("very-secret-passphrase", body["email"], body["full_name"]):
        assert secret not in stored

    listed = admin.get("/admin/audit", params={"size": 5}).json()["items"]
    assert listed[0]["action"] == "admin.user_created"
    assert listed[0]["entity_id"] == data["id"]
    assert "very-secret-passphrase" not in str(listed)


def test_password_is_stored_as_an_argon2_hash(admin, db):
    body = new_user()
    admin.post("/admin/users", json=body)
    stored = db.scalars(select(User).where(User.email == body["email"])).one()
    assert stored.password_hash.startswith("$argon2")
    assert NEW_PASSWORD not in stored.password_hash


def test_admins_can_be_created_too(admin):
    body = new_user(role="admin")
    assert admin.post("/admin/users", json=body).json()["role"] == "admin"


def test_caregiver_accounts_are_not_created_here(admin, db):
    body = new_user(role="caregiver")
    assert admin.post("/admin/users", json=body).status_code == 422
    assert db.scalars(select(User).where(User.email == body["email"])).first() is None


@pytest.mark.parametrize(
    "overrides",
    [
        {"password": "short-11-ch"},  # 11 characters
        {"password": ""},
        {"password": "x" * 129},
        {"password": " " * 12},  # only spaces
        {"password": "\t\n" * 6},
        {"password": None},
        {"password": "a\x00" + "b" * 12},
        {"email": "not-an-email"},
        {"email": ""},
        {"email": None},
        {"email": "a" * 250 + "@example.org"},
        {"email": "a\x00b@example.org"},
        {"full_name": ""},
        {"full_name": "   "},
        {"full_name": "n" * 121},
        {"full_name": "Nome\x00"},
        {"full_name": None},
        {"role": "superuser"},
        {"role": ""},
        {"role": None},
        {"is_active": False},  # unknown field
    ],
)
def test_invalid_input_is_422_and_writes_nothing(admin, db, overrides):
    body = new_user(**overrides)
    users = db.scalar(select(func.count()).select_from(User))
    audits = db.scalar(
        select(func.count()).select_from(AuditLog).where(AuditLog.action == "admin.user_created")
    )
    response = admin.post("/admin/users", json=body)
    assert response.status_code == 422
    assert db.scalar(select(func.count()).select_from(User)) == users
    assert (
        db.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(AuditLog.action == "admin.user_created")
        )
        == audits
    )
    # Validation errors must not echo the password back.
    assert NEW_PASSWORD not in response.text


@pytest.mark.parametrize("missing", ["email", "full_name", "role", "password"])
def test_missing_field_is_422(admin, missing):
    body = new_user()
    del body[missing]
    assert admin.post("/admin/users", json=body).status_code == 422


def test_boundary_sizes_are_accepted(admin):
    body = new_user(full_name="n" * 120, password="p" * 128)
    assert admin.post("/admin/users", json=body).status_code == 201
    assert admin.post("/admin/users", json=new_user(password="p" * 12)).status_code == 201


def test_name_is_trimmed(admin):
    assert admin.post("/admin/users", json=new_user(full_name="  Anna  ")).json()["full_name"] == (
        "Anna"
    )


def test_error_details_use_the_api_wording_the_web_maps(admin):
    # API details are English; web/src/lib/api/errors.ts turns them into Italian (#34).
    body = new_user()
    admin.post("/admin/users", json=body)
    assert admin.post("/admin/users", json=body).json()["detail"] == "email already registered"
    assert admin.post("/admin/users", json=new_user(role="caregiver")).json()["detail"] == (
        "only operator and admin accounts can be created here"
    )


def test_malformed_json_is_422(admin):
    response = admin.post(
        "/admin/users", content=b"{not json", headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 422

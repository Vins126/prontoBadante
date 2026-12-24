"""`audit()` and `GET /admin/audit` against PostgreSQL."""

from collections.abc import Iterator
from types import SimpleNamespace
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import audit
from app.db import get_engine
from app.main import app
from app.models import AuditLog, User
from app.models.enums import Role

pytestmark = pytest.mark.db
PASSWORD = "synthetic-password"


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


def logged_in(email: str) -> TestClient:
    client = TestClient(app, base_url="https://testserver")
    result = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert result.status_code == 200
    if result.json()["requires_totp"]:  # staff 2FA (A2): enrol like a first login
        import pyotp

        uri = client.post("/auth/totp/setup").json()["otpauth_uri"]
        code = pyotp.parse_uri(uri).now()
        token = result.json()["challenge_token"]
        verified = client.post("/auth/totp/verify", json={"challenge_token": token, "code": code})
        assert verified.status_code == 204
    return client


def fake_request(host: str | None) -> SimpleNamespace:
    return SimpleNamespace(client=None if host is None else SimpleNamespace(host=host))


def test_audit_writes_a_row_with_actor_and_ip(db):
    actor = make_account(db, Role.ADMIN)
    action = f"test.{uuid4().hex[:12]}"
    audit(db, actor, action, "thing", "42", fake_request("203.0.113.7"), count=3, kind="x")
    db.commit()
    row = db.scalars(select(AuditLog).where(AuditLog.action == action)).one()
    assert (row.actor_user_id, row.actor_kind) == (actor.id, "user")
    assert (row.entity_type, row.entity_id) == ("thing", "42")
    assert str(row.ip) == "203.0.113.7"
    assert row.details == {"count": 3, "kind": "x"}


def test_audit_without_actor_request_or_details(db):
    action = f"test.{uuid4().hex[:12]}"
    audit(db, None, action, "thing", None)
    db.commit()
    row = db.scalars(select(AuditLog).where(AuditLog.action == action)).one()
    assert (row.actor_user_id, row.actor_kind, row.entity_id) == (None, "system", None)
    assert row.ip is None
    assert row.details is None


@pytest.mark.parametrize("host", ["testserver", "not-an-ip", "", None])
def test_audit_ignores_a_peer_that_is_not_an_ip(db, host):
    action = f"test.{uuid4().hex[:12]}"
    audit(db, None, action, "thing", "1", fake_request(host))
    db.commit()
    assert db.scalars(select(AuditLog.ip).where(AuditLog.action == action)).one() is None


def test_audit_stores_ipv6(db):
    action = f"test.{uuid4().hex[:12]}"
    audit(db, None, action, "thing", "1", fake_request("2001:db8::1"))
    db.commit()
    assert str(db.scalars(select(AuditLog.ip).where(AuditLog.action == action)).one()) == (
        "2001:db8::1"
    )


@pytest.mark.parametrize(
    "arguments",
    [
        ("", "thing", "1"),
        ("a" * 61, "thing", "1"),
        ("act", "", "1"),
        ("act", "t" * 41, "1"),
        ("act", "thing", "i" * 65),
        ("a\x00b", "thing", "1"),
        ("act", "thing", "1\x00"),
    ],
)
def test_audit_refuses_values_the_table_cannot_hold(db, arguments):
    with pytest.raises(ValueError):
        audit(db, None, *arguments)
    assert not db.new


def test_audit_refuses_nul_in_details(db):
    with pytest.raises(ValueError):
        audit(db, None, "act", "thing", "1", note="a\x00b")
    assert not db.new


def test_audit_rolls_back_with_the_caller(db):
    action = f"test.{uuid4().hex[:12]}"
    audit(db, None, action, "thing", "1")
    db.rollback()
    assert db.scalars(select(AuditLog).where(AuditLog.action == action)).first() is None


def test_audit_endpoint_pages_newest_first(db):
    admin = make_account(db, Role.ADMIN)
    client = logged_in(admin.email)  # the login row is older than the five below
    tag = uuid4().hex[:10]
    for number in range(5):
        audit(db, admin, f"test.{tag}.{number}", "thing", str(number))
        db.commit()  # one transaction each, so `at` also grows

    first = client.get("/admin/audit", params={"page": 1, "size": 2}).json()
    second = client.get("/admin/audit", params={"page": 2, "size": 2}).json()
    assert [item["action"] for item in first["items"]] == [f"test.{tag}.4", f"test.{tag}.3"]
    assert [item["action"] for item in second["items"]] == [f"test.{tag}.2", f"test.{tag}.1"]
    assert first["total"] == second["total"] >= 6  # five rows plus the login of this admin
    assert first["items"][0]["actor_user_id"] == str(admin.id)
    assert first["items"][0]["actor_kind"] == "user"
    assert set(first["items"][0]) == {
        "id", "at", "actor_user_id", "actor_name", "actor_kind",
        "action", "entity_type", "entity_id",
    }  # fmt: skip

    everything = client.get("/admin/audit", params={"size": 200}).json()["items"]
    ids = [item["id"] for item in everything]
    assert ids == sorted(ids, reverse=True)


def test_audit_endpoint_orders_rows_of_one_transaction_by_id(db):
    admin = make_account(db, Role.ADMIN)
    client = logged_in(admin.email)
    tag = uuid4().hex[:10]
    for number in range(3):
        audit(db, admin, f"test.{tag}.{number}", "thing", str(number))
    db.commit()  # same `at` for the three rows
    items = client.get("/admin/audit", params={"size": 3}).json()["items"]
    assert [item["action"] for item in items] == [f"test.{tag}.{n}" for n in (2, 1, 0)]


@pytest.mark.parametrize(
    "params",
    [{"page": 0}, {"page": -1}, {"size": 0}, {"size": 201}, {"page": "x"}, {"size": ""}],
)
def test_audit_endpoint_rejects_bad_paging(db, params):
    admin = make_account(db, Role.ADMIN)
    assert logged_in(admin.email).get("/admin/audit", params=params).status_code == 422


@pytest.mark.parametrize("page", [10**6, 2**63, 10**30])
def test_audit_endpoint_answers_empty_beyond_the_last_page(db, page):
    admin = make_account(db, Role.ADMIN)
    response = logged_in(admin.email).get("/admin/audit", params={"page": page, "size": 200})
    assert response.status_code == 200
    assert response.json()["items"] == []
    assert response.json()["total"] >= 1


@pytest.mark.parametrize("role", [Role.OPERATOR, Role.CAREGIVER])
def test_audit_endpoint_is_for_admins_only(db, role):
    account = make_account(db, role)
    assert logged_in(account.email).get("/admin/audit").status_code == 403
    assert TestClient(app).get("/admin/audit").status_code == 401

"""Integration tests with real password checks, cookies and PostgreSQL sessions."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from time import time
from unittest.mock import patch
from uuid import uuid4

import pyotp
import pytest
from alembic import command
from alembic.config import Config
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import tokens
from app.config import get_settings
from app.db import get_engine
from app.main import app
from app.models import AuditLog, User
from app.models.enums import Role

pytestmark = pytest.mark.db
PASSWORD = "synthetic-password"


@pytest.fixture(scope="module", autouse=True)
def migrated() -> None:
    # CI starts with an empty database. Do not rely on test_db running first.
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture
def browser() -> Iterator[TestClient]:
    with TestClient(app, base_url="https://testserver") as client:
        yield client


@pytest.fixture
def db() -> Iterator[Session]:
    with Session(get_engine(), expire_on_commit=False) as session:
        yield session


@pytest.fixture
def user(db: Session) -> User:
    account = User(
        email=f"{uuid4()}@example.org",
        full_name="Test Account",
        password_hash=PasswordHasher().hash(PASSWORD),
        role=Role.CAREGIVER,
    )
    db.add(account)
    db.commit()
    return account


def login(browser: TestClient, email: str, password: str = PASSWORD):
    return browser.post("/auth/login", json={"email": email, "password": password})


def complete_enrollment(browser, result):
    assert result.json()["requires_totp"] is True
    uri = browser.post("/auth/totp/setup").json()["otpauth_uri"]
    verified = browser.post(
        "/auth/totp/verify",
        json={
            "challenge_token": result.json()["challenge_token"],
            "code": pyotp.parse_uri(uri).now(),
        },
    )
    assert verified.status_code == 204
    return verified


@pytest.mark.parametrize("role", [Role.CAREGIVER, Role.OPERATOR, Role.ADMIN])
def test_login_me_and_logout(browser, db, user, role):
    user.role = role
    db.commit()
    assert browser.get("/auth/me").status_code == 401
    result = login(browser, user.email)
    assert result.status_code == 200
    staff = role != Role.CAREGIVER
    if staff:
        result = complete_enrollment(browser, result)
    else:
        assert result.json() == {"requires_totp": False, "challenge_token": None}
    cookie = result.headers["set-cookie"].lower()
    assert cookie.startswith("pb_session=")
    for attribute in ("httponly", "secure", "samesite=lax", "max-age=28800", "path=/"):
        assert attribute in cookie.split("; ")
    original = browser.cookies["pb_session"]

    me = browser.get("/auth/me")
    assert me.status_code == 200
    assert me.json() == {
        "id": str(user.id),
        "email": user.email,
        "full_name": user.full_name,
        "role": role.value,
        "totp_enabled": staff,
    }
    db.refresh(user)
    assert user.last_login_at is not None
    audit = db.scalars(
        select(AuditLog).where(AuditLog.actor_user_id == user.id).order_by(AuditLog.id)
    ).all()
    expected = ["auth.login", "auth.totp_enabled"] if staff else ["auth.login"]
    assert [entry.action for entry in audit] == expected
    assert audit[0].details["outcome"] == ("challenge" if staff else "success")

    assert browser.post("/auth/logout").status_code == 204
    assert "pb_session" not in browser.cookies
    assert browser.get("/auth/me").status_code == 401
    browser.cookies.set("pb_session", original)
    assert browser.get("/auth/me").status_code == 401


def test_operator_cannot_access_admin_route(browser, db, user):
    user.role = Role.OPERATOR
    db.commit()
    result = login(browser, user.email)
    assert result.status_code == 200
    complete_enrollment(browser, result)
    assert browser.get("/auth/me").status_code == 200
    assert browser.get("/admin/weights").status_code == 403


def test_logout_revokes_only_the_current_session(browser, user):
    with TestClient(app, base_url="https://testserver") as other:
        assert login(browser, user.email).status_code == 200
        assert login(other, user.email).status_code == 200
        assert browser.get("/auth/me").status_code == 200
        assert browser.post("/auth/logout").status_code == 204
        assert other.get("/auth/me").status_code == 200


def test_failed_login_is_uniform_and_audited(browser, db, user):
    wrong = login(browser, user.email, "incorrect-password")
    unknown = login(browser, f"{uuid4()}@example.org")
    user.is_active = False
    db.commit()
    inactive = login(browser, user.email)
    assert wrong.status_code == unknown.status_code == inactive.status_code == 401
    assert wrong.content == unknown.content == inactive.content
    assert "pb_session" not in browser.cookies
    db.refresh(user)
    assert user.last_login_at is None
    failures = db.scalars(
        select(AuditLog).where(AuditLog.entity_id == str(user.id), AuditLog.action == "auth.login")
    ).all()
    assert len(failures) == 2
    for event in failures:
        assert event.details["outcome"] == "failure"
        assert user.email not in str(event.details)
        assert PASSWORD not in str(event.details)


@pytest.mark.parametrize("known", [True, False])
def test_rate_limit_per_email_and_rolling_window(browser, user, known):
    email = user.email if known else f"{uuid4()}@example.org"
    for _ in range(5):
        assert login(browser, email, "wrong-password").status_code == 401
    assert login(browser, email.upper(), "wrong-password").status_code == 429
    assert login(browser, f"{uuid4()}@example.org").status_code == 401
    with patch("app.auth.passwords.datetime") as clock:
        clock.now.return_value = datetime.now(UTC) + timedelta(minutes=14)
        assert login(browser, email, "wrong-password").status_code == 429
        clock.now.return_value = datetime.now(UTC) + timedelta(minutes=16)
        assert login(browser, email, "wrong-password").status_code == 401


def test_parallel_attempts_share_the_limit(browser, user):
    for _ in range(4):
        assert login(browser, user.email, "wrong-password").status_code == 401
    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = [pool.submit(login, browser, user.email, "wrong-password") for _ in range(2)]
        assert sorted(attempt.result().status_code for attempt in attempts) == [401, 429]


def test_tampered_expired_and_malformed_cookies(browser, user, monkeypatch):
    now = int(time())
    monkeypatch.setattr(tokens, "time", lambda: now)
    assert login(browser, user.email).status_code == 200
    cookie = browser.cookies["pb_session"]
    browser.cookies.clear()
    tampered = cookie[:-1] + ("0" if cookie[-1] != "0" else "1")
    for value in (tampered, "invalid", "a.b.c.d"):
        browser.cookies.set("pb_session", value)
        assert browser.get("/auth/me").status_code == 401
    browser.cookies.set("pb_session", cookie)
    now += 8 * 3600 - 1
    assert browser.get("/auth/me").status_code == 200
    now += 1
    assert browser.get("/auth/me").status_code == 401


@pytest.mark.parametrize("role", [Role.OPERATOR, Role.ADMIN])
def test_totp_staff_get_only_a_five_minute_challenge(browser, db, user, role, monkeypatch):
    user.role = role
    user.totp_enabled = True
    db.commit()
    now = int(time())
    monkeypatch.setattr(tokens, "time", lambda: now)
    result = login(browser, user.email)
    assert result.status_code == 200
    assert result.json()["requires_totp"] is True
    assert "pb_session" not in browser.cookies
    challenge = result.json()["challenge_token"]
    browser.cookies.set("pb_session", challenge)
    assert browser.get("/auth/me").status_code == 401
    db.refresh(user)
    assert user.last_login_at is None
    audit = db.scalars(select(AuditLog).where(AuditLog.actor_user_id == user.id)).one()
    assert audit.details["outcome"] == "challenge"
    now += 299
    assert tokens.verify_token(db, challenge, "challenge")[0].id == user.id
    assert tokens.verify_token(db, challenge + "x", "challenge") is None
    now += 1
    assert tokens.verify_token(db, challenge, "challenge") is None


def test_password_rehash_and_session_invalidation(browser, db, user):
    user.password_hash = PasswordHasher(time_cost=1).hash(PASSWORD)
    db.commit()
    assert login(browser, user.email).status_code == 200
    db.refresh(user)
    assert not PasswordHasher().check_needs_rehash(user.password_hash)
    assert browser.get("/auth/me").status_code == 200
    user.password_hash = PasswordHasher().hash("changed-password")
    db.commit()
    assert browser.get("/auth/me").status_code == 401
    assert login(browser, user.email, "changed-password").status_code == 200
    user.is_active = False
    db.commit()
    assert browser.get("/auth/me").status_code == 401


def test_credentialed_cors_only_for_web_origin(browser):
    origin = get_settings().web_base_url.rstrip("/")
    headers = {
        "Origin": origin,
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type",
    }
    preflight = browser.options("/auth/login", headers=headers)
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == origin
    assert preflight.headers["access-control-allow-credentials"] == "true"
    headers["Origin"] = "https://other.example.org"
    denied = browser.options("/auth/login", headers=headers)
    assert "access-control-allow-origin" not in denied.headers

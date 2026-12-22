"""A2 integration tests with PostgreSQL, signed cookies and real authenticator codes."""

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from time import time
from uuid import uuid4

import pyotp
import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.auth import devices, tokens, totp
from app.main import app
from app.models import AuditLog, User
from app.models.enums import Role
from tests.test_auth import browser as browser
from tests.test_auth import db as db
from tests.test_auth import login
from tests.test_auth import migrated as migrated
from tests.test_auth import user as user

pytestmark = pytest.mark.db


@pytest.fixture
def staff(db, user):
    user.role = Role.OPERATOR
    db.commit()
    return user


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    now = int(time())
    monkeypatch.setattr(tokens, "time", lambda: now)
    monkeypatch.setattr(totp, "time", lambda: now)

    def advance(seconds=0):
        nonlocal now
        now += seconds
        return now

    return advance


def challenge(browser, staff):
    response = login(browser, staff.email)
    assert response.status_code == 200
    assert response.json()["requires_totp"] is True
    assert response.headers["cache-control"] == "no-store"
    return response.json()["challenge_token"]


def setup(browser):
    response = browser.post("/auth/totp/setup")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert list(response.json()) == ["otpauth_uri"]
    return pyotp.parse_uri(response.json()["otpauth_uri"])


def verify(browser, token, code):
    return browser.post("/auth/totp/verify", json={"challenge_token": token, "code": code})


def events(db, staff):
    return db.scalars(
        select(AuditLog).where(AuditLog.actor_user_id == staff.id).order_by(AuditLog.id)
    ).all()


@pytest.mark.parametrize("role", [Role.ADMIN, Role.OPERATOR])
def test_pending_access_and_secret_privacy(browser, db, staff, role, clock, caplog):
    caplog.set_level(logging.INFO)
    staff.role = role
    db.commit()
    assert browser.post("/auth/totp/setup").status_code == 401
    token = challenge(browser, staff)
    pending = browser.cookies[tokens.COOKIE]
    assert pending != token
    assert browser.get("/auth/me").status_code == 403
    assert browser.get("/admin/users").status_code == 403
    assert browser.post("/auth/logout").status_code == 403
    otp = setup(browser)
    assert otp.issuer == "prontoBadante"
    assert otp.interval == 30
    db.refresh(staff)
    assert staff.last_login_at is None
    assert not staff.totp_enabled
    assert staff.totp_secret_encrypted and otp.secret not in staff.totp_secret_encrypted

    code = otp.at(clock())
    result = verify(browser, token, code)
    assert result.status_code == 204 and result.content == b""
    assert browser.cookies[tokens.COOKIE] != pending
    me = browser.get("/auth/me")
    assert me.json()["totp_enabled"] is True
    denied = browser.post("/auth/totp/setup")
    assert denied.status_code == 403
    audit = events(db, staff)
    assert [row.action for row in audit] == ["auth.login", "auth.totp_enabled"]
    details = str([row.details for row in audit])
    assert otp.secret not in (token + pending + str(result.headers) + me.text + denied.text)
    for value in (otp.secret, staff.email, token, pending):
        assert value not in caplog.text
        assert value not in details
    assert audit[-1].details == {"step": clock() // 30}


def test_replay_across_logins_and_consumed_challenge(browser, staff, clock):
    first = challenge(browser, staff)
    otp = setup(browser)
    code = otp.at(clock())
    assert verify(browser, first, code).status_code == 204
    assert browser.post("/auth/logout").status_code == 204
    token = challenge(browser, staff)
    assert tokens.COOKIE not in browser.cookies
    assert verify(browser, token, code).status_code == 401
    assert tokens.COOKIE not in browser.cookies
    assert verify(browser, token, otp.at(clock(30))).status_code == 204
    assert browser.get("/auth/me").json()["id"] == str(staff.id)
    browser.cookies.clear()
    assert verify(browser, token, otp.at(clock(30))).status_code == 401


@pytest.mark.parametrize("offset, expected", [(-2, 401), (-1, 204), (0, 204), (1, 204), (2, 401)])
def test_clock_skew(browser, staff, clock, offset, expected):
    token = challenge(browser, staff)
    otp = setup(browser)
    assert verify(browser, token, otp.at(clock() + offset * 30)).status_code == expected


def test_expired_login(browser, staff, clock):
    token = challenge(browser, staff)
    otp = setup(browser)
    clock(301)
    assert verify(browser, token, otp.at(clock())).status_code == 401
    assert browser.post("/auth/totp/setup").status_code == 401


def test_wrong_codes_invalidate_only_that_challenge(browser, db, staff, clock):
    first = challenge(browser, staff)
    otp = setup(browser)
    assert verify(browser, first, otp.at(clock())).status_code == 204
    browser.cookies.clear()
    token = challenge(browser, staff)
    other = challenge(browser, staff)
    clock(30)
    wrong = next(
        f"{i:06d}" for i in range(4) if not otp.verify(f"{i:06d}", for_time=clock(), valid_window=1)
    )
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(lambda _: verify(browser, token, wrong), range(6)))
    assert all(r.status_code == 401 for r in results)
    assert verify(browser, token, otp.at(clock())).status_code == 401
    failures = [row for row in events(db, staff) if row.action == "auth.totp_failed"]
    assert len(failures) == 5
    assert all(row.details is None for row in failures)
    assert verify(browser, other, otp.at(clock())).status_code == 204


def test_concurrent_setup_and_verification(browser, staff, clock):
    first = challenge(browser, staff)
    with ThreadPoolExecutor(max_workers=2) as pool:
        otp, repeated = pool.map(lambda _: setup(browser), range(2))
        assert otp.secret == repeated.secret
        assert verify(browser, first, otp.at(clock())).status_code == 204
        browser.cookies.clear()
        challenges = [challenge(browser, staff) for _ in range(2)]
        code = otp.at(clock(30))
        results = pool.map(lambda token: verify(browser, token, code), challenges)
        assert sorted(r.status_code for r in results) == [204, 401]


def test_fresh_enrollment_replaces_unconfirmed_setup(browser, staff, clock):
    old = challenge(browser, staff)
    old_cookie = browser.cookies[tokens.COOKIE]
    previous = setup(browser)
    current = challenge(browser, staff)
    otp = setup(browser)
    assert otp.secret != previous.secret
    browser.cookies.clear()
    browser.cookies.set(tokens.COOKIE, old_cookie)
    assert browser.post("/auth/totp/setup").status_code == 401
    assert verify(browser, old, otp.at(clock())).status_code == 401
    browser.cookies.clear()
    assert verify(browser, current, otp.at(clock())).status_code == 204


def test_role_and_identity_binding(browser, db, user, clock):
    assert login(browser, user.email).status_code == 200
    assert browser.post("/auth/totp/setup").status_code == 403
    cookie = browser.cookies[tokens.COOKIE]
    assert verify(browser, cookie, "000000").status_code == 401
    user.role = Role.ADMIN
    db.commit()
    token = challenge(browser, user)
    otp = setup(browser)
    code = otp.at(clock())
    other = User(
        email=f"{uuid4()}@example.org",
        full_name="Other Staff",
        password_hash=user.password_hash,
        role=user.role,
    )
    db.add(other)
    db.commit()
    assert verify(browser, token.replace(str(user.id), str(other.id)), code).status_code == 401
    db.refresh(other)
    assert not other.totp_enabled and other.totp_secret_encrypted is None
    assert verify(browser, browser.cookies[tokens.COOKIE], code).status_code == 401
    user.is_active = False
    db.commit()
    assert verify(browser, token, code).status_code == 401
    assert browser.post("/auth/totp/setup").status_code == 401


def test_invalid_input_is_redacted(browser, staff, caplog):
    caplog.set_level(logging.INFO)
    token = challenge(browser, staff)
    secret = setup(browser).secret
    bad_login = login(browser, staff.email, secret + "\x00")
    assert bad_login.status_code == 422
    assert secret not in bad_login.text and staff.email not in bad_login.text
    for body in (
        {},
        {"challenge_token": token},
        {"code": "123456"},
        {"challenge_token": token, "code": ""},
        {"challenge_token": token, "code": secret + "\x00"},
        {"challenge_token": token, "code": "9" * 100_000},
        {"challenge_token": token, "code": "123456", "user_id": staff.email},
    ):
        result = browser.post("/auth/totp/verify", json=body)
        assert result.status_code == 422
        assert len(result.content) < 300
        for value in (token, secret, staff.email, "123456"):
            assert value not in result.text
            assert value not in caplog.text
    for bad in ("", "x" * 100_000, token + "x"):
        assert verify(browser, bad, "123456").status_code == 401
    assert verify(browser, token, "\N{FULLWIDTH DIGIT ONE}" * 6).status_code == 401


def test_pre_a2_staff_session_cannot_access_protected_routes(browser, staff):
    # A1 signed ordinary sessions for staff who had not yet enrolled.
    browser.cookies.set(tokens.COOKIE, tokens.issue_token(staff, 1, "session"))
    assert browser.get("/auth/me").status_code == 401
    assert browser.post("/auth/totp/setup").status_code == 401


def test_unreadable_secret_fails_closed(browser, staff, db, clock):
    token = challenge(browser, staff)
    otp = setup(browser)
    db.refresh(staff)
    staff.totp_secret_encrypted = "invalid"
    db.commit()
    assert browser.post("/auth/totp/setup").status_code == 401
    assert verify(browser, token, otp.at(clock())).status_code == 401
    db.refresh(staff)
    assert not staff.totp_enabled


def test_wrong_codes_are_limited_across_challenges(browser, db, staff, clock):
    """Knowing the password must not give unlimited guesses: each login opens a new challenge."""
    token = challenge(browser, staff)
    otp = setup(browser)
    assert verify(browser, token, otp.at(clock())).status_code == 204
    clock(90)
    wrong = "000000" if otp.at(clock()) != "000000" else "111111"
    for _ in range(2):
        token = challenge(browser, staff)
        assert [verify(browser, token, wrong).status_code for _ in range(5)] == [401] * 5

    token = challenge(browser, staff)
    browser.cookies.clear()
    blocked = verify(browser, token, otp.at(clock()))
    assert blocked.status_code == 429
    assert tokens.COOKIE not in browser.cookies

    # The window slides: once those attempts are old, the right code works again.
    for row in db.scalars(select(AuditLog).where(AuditLog.action == "auth.totp_failed")):
        row.at -= totp._WINDOW
    db.commit()
    assert verify(browser, token, otp.at(clock())).status_code == 204


def remember(browser, staff, clock):
    """First login on this browser, ticking "remember this computer"."""
    token = challenge(browser, staff)
    otp = setup(browser)
    body = {"challenge_token": token, "code": otp.at(clock()), "remember_device": True}
    response = browser.post("/auth/totp/verify", json=body)
    assert response.status_code == 204
    return otp, devices.cookie_name(staff)


def test_remembered_browser_skips_the_code_but_never_the_password(browser, db, staff, clock):
    _, cookie = remember(browser, staff, clock)
    assert browser.post("/auth/logout").status_code == 204
    assert cookie in browser.cookies

    assert login(browser, staff.email, "wrong-password-123").status_code == 401
    assert browser.get("/auth/me").status_code == 401
    response = login(browser, staff.email)
    assert response.json() == {"requires_totp": False, "challenge_token": None}
    assert browser.get("/auth/me").json()["id"] == str(staff.id)
    actions = [(row.action, (row.details or {}).get("outcome")) for row in events(db, staff)]
    assert actions[-1] == ("auth.login", "trusted_device")
    assert "auth.device_remembered" in [action for action, _ in actions]


def test_browser_is_not_remembered_unless_asked(browser, staff, clock):
    token = challenge(browser, staff)
    assert verify(browser, token, setup(browser).at(clock())).status_code == 204
    assert devices.cookie_name(staff) not in browser.cookies
    browser.post("/auth/logout")
    challenge(browser, staff)


@pytest.mark.parametrize("change", ["expired", "password", "authenticator", "forged"])
def test_remembered_browser_is_forgotten(browser, db, staff, clock, change):
    _, cookie = remember(browser, staff, clock)
    browser.post("/auth/logout")
    value = browser.cookies[cookie]
    if change == "expired":
        [device] = devices.of_user(db, staff.id)
        device.expires_at = datetime.now(UTC)
        db.commit()
    elif change == "password":
        # Same password, new salt: any password change replaces the hash.
        staff.password_hash = PasswordHasher().hash("correct horse battery staple")
        db.commit()
    elif change == "authenticator":
        staff.totp_secret_encrypted = "replaced"
        db.commit()
    else:
        value = value[:-1] + ("0" if value[-1] != "0" else "1")
    assert devices.find(db, staff, value) is None


def test_remembered_browser_is_only_for_its_account(browser, db, staff, clock):
    _, cookie = remember(browser, staff, clock)
    other = User(id=uuid4(), password_hash="x", totp_enabled=True, role=Role.ADMIN)
    assert devices.find(db, other, browser.cookies[cookie]) is None


SAFARI = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Version/19.0 Safari/605.1.15"


def test_a_revoked_computer_is_asked_for_the_code(browser, db, staff, clock):
    browser.headers["user-agent"] = SAFARI
    remember(browser, staff, clock)
    [mine] = browser.get("/auth/devices").json()
    assert (mine["label"], mine["current"]) == ("Safari su Mac", True)
    with TestClient(app, base_url="https://testserver") as other:
        # Another browser of the same person sees it, and that it is not itself.
        token = challenge(other, staff)
        clock(60)
        otp = pyotp.TOTP(totp._cipher(staff).decrypt(_secret(db, staff)).decode())
        assert verify(other, token, otp.at(clock())).status_code == 204
        [seen] = other.get("/auth/devices").json()
        assert (seen["id"], seen["current"]) == (mine["id"], False)
        assert other.delete(f"/auth/devices/{mine['id']}").status_code == 204
        assert other.delete(f"/auth/devices/{mine['id']}").status_code == 404
        assert other.get("/auth/devices").json() == []
    browser.post("/auth/logout")
    assert login(browser, staff.email).json()["requires_totp"] is True
    assert "auth.devices_forgotten" in [event.action for event in events(db, staff)]


def _secret(db, staff) -> str:
    db.expire_all()
    return db.get_one(User, staff.id).totp_secret_encrypted


def test_each_use_is_written_and_remembering_again_keeps_one_row(browser, db, staff, clock):
    otp, _ = remember(browser, staff, clock)
    [device] = devices.of_user(db, staff.id)
    device.last_used_at = device.created_at = datetime(2026, 1, 1, tzinfo=UTC)
    db.commit()
    browser.post("/auth/logout")
    assert login(browser, staff.email).json()["requires_totp"] is False
    [row] = browser.get("/auth/devices").json()
    assert row["created_at"].startswith("2026-01-01")
    assert not row["last_used_at"].startswith("2026-01-01")

    device_id, clean = device.id, browser.cookies[devices.cookie_name(staff)]
    del browser.cookies[tokens.COOKIE]
    # Asked for the code again after the row expired: a new row.
    device.expires_at = datetime.now(UTC)
    db.commit()
    token = challenge(browser, staff)
    clock(60)
    body = {"challenge_token": token, "code": otp.at(clock()), "remember_device": True}
    assert browser.post("/auth/totp/verify", json=body).status_code == 204
    db.expire_all()
    assert [d.id for d in devices.of_user(db, staff.id)] != [device_id]
    assert browser.cookies[devices.cookie_name(staff)] != clean
    assert devices.forget_expired(db) >= 1
    db.commit()


def test_a_user_cannot_touch_the_computers_of_another(browser, db, staff, clock, client, as_role):
    remember(browser, staff, clock)
    [mine] = browser.get("/auth/devices").json()
    as_role(Role.OPERATOR)
    assert client.get("/auth/devices").json() == []
    assert client.delete(f"/auth/devices/{mine['id']}").status_code == 404
    assert client.delete("/auth/devices").status_code == 204
    assert client.delete(f"/admin/users/{staff.id}/devices").status_code == 403
    as_role(Role.CAREGIVER)
    assert client.get("/auth/devices").status_code == 403
    app.dependency_overrides.clear()
    assert len(devices.of_user(db, staff.id)) == 1


def test_an_admin_forgets_the_computers_of_another(browser, db, staff, clock, client, as_role):
    remember(browser, staff, clock)
    admin = as_role(Role.ADMIN)
    db.add(
        User(
            id=admin.id,
            email=f"{admin.id}@example.org",
            full_name="A",
            password_hash="x",
            role=Role.ADMIN,
        )
    )
    db.commit()
    assert client.delete(f"/admin/users/{staff.id}/devices").status_code == 204
    assert client.delete(f"/admin/users/{uuid4()}/devices").status_code == 404
    app.dependency_overrides.clear()
    browser.post("/auth/logout")
    assert login(browser, staff.email).json()["requires_totp"] is True
    row = db.scalars(
        select(AuditLog).where(
            AuditLog.action == "admin.devices_forgotten", AuditLog.entity_id == str(staff.id)
        )
    ).one()
    assert (row.actor_user_id, row.details) == (admin.id, {"count": 1})


@pytest.mark.parametrize(
    ("user_agent", "label"),
    [
        (SAFARI, "Safari su Mac"),
        ("Mozilla/5.0 (iPhone; CPU iPhone OS 19_0) CriOS/140.0 Safari/604.1", "Chrome su iPhone"),
        ("Mozilla/5.0 (Windows NT 10.0) Chrome/140.0 Safari/537.36 Edg/140.0", "Edge su Windows"),
        (
            "Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0",
            "Firefox su Linux",
        ),
        ("curl/8", "Browser"),
        (None, "Browser"),
    ],
)
def test_the_name_of_a_computer(user_agent, label):
    assert devices.describe(user_agent) == label

"""A2 integration tests with PostgreSQL, signed cookies and real authenticator codes."""

import logging
from concurrent.futures import ThreadPoolExecutor
from time import time
from uuid import uuid4

import pyotp
import pytest
from argon2 import PasswordHasher
from sqlalchemy import select

from app.auth import tokens, totp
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
    return otp, tokens.device_cookie(staff)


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
    assert tokens.device_cookie(staff) not in browser.cookies
    browser.post("/auth/logout")
    challenge(browser, staff)


@pytest.mark.parametrize("change", ["expired", "password", "authenticator", "forged"])
def test_remembered_browser_is_forgotten(browser, db, staff, clock, change):
    _, cookie = remember(browser, staff, clock)
    browser.post("/auth/logout")
    value = browser.cookies[cookie]
    if change == "expired":
        clock(tokens.DEVICE_SECONDS)
    elif change == "password":
        # Same password, new salt: any password change replaces the hash.
        staff.password_hash = PasswordHasher().hash("correct horse battery staple")
        db.commit()
    elif change == "authenticator":
        staff.totp_secret_encrypted = "replaced"
        db.commit()
    else:
        value = value[:-1] + ("0" if value[-1] != "0" else "1")
    assert tokens.is_trusted_device(staff, value) is False


def test_remembered_browser_is_only_for_its_account(browser, staff, clock):
    _, cookie = remember(browser, staff, clock)
    other = User(id=uuid4(), password_hash="x", totp_enabled=True, role=Role.ADMIN)
    assert tokens.is_trusted_device(other, browser.cookies[cookie]) is False

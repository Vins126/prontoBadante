# ruff: noqa: F401, F811 - the fixtures imported below are also arguments
"""Password reset, second factor reset and disabled accounts (#97)."""

import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

import pyotp
import pytest
from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import password_reset
from app.db import get_engine, get_session
from app.main import app
from app.models import AuditLog, User
from app.models.enums import Role
from app.routers.admin import set_user_active
from app.schemas.admin import UserActiveIn
from app.security import current_user
from tests.test_auth import PASSWORD, browser, db, login, migrated, user

pytestmark = pytest.mark.db
NEW = "another-synthetic-password"


@pytest.fixture(autouse=True)
def mails(monkeypatch) -> list[tuple[str, str, str]]:
    sent: list[tuple[str, str, str]] = []
    monkeypatch.setattr(password_reset, "send_email", lambda *mail: sent.append(mail))
    return sent


@pytest.fixture(autouse=True)
def fresh_peer(monkeypatch, request) -> None:
    """Each test asks from its own address: the limit by peer counts across tests."""
    monkeypatch.setattr(password_reset, "peer", lambda host: request.node.name)


@pytest.fixture
def admin(db, user) -> User:
    account = User(
        email=f"admin-{user.id}@example.org", full_name="A", password_hash="x", role=Role.ADMIN
    )
    db.add(account)
    db.commit()
    return account


def ask(browser, email: str):
    return browser.post("/auth/password-reset", json={"email": email})


def confirm(browser, token: str, password: str = NEW):
    return browser.post("/auth/password-reset/confirm", json={"token": token, "password": password})


def token_in(mail: tuple[str, str, str]) -> str:
    [link] = re.findall(r"https?://\S+", mail[2])
    # In the fragment: it never reaches a server log.
    assert urlsplit(link).path == "/login/nuova-password"
    assert urlsplit(link).query == ""
    return urlsplit(link).fragment


def test_the_link_changes_the_password_once_and_ends_the_sessions(browser, db, user, mails) -> None:
    assert login(browser, user.email).status_code == 200
    assert ask(browser, user.email.upper()).status_code == 202
    assert ask(browser, user.email).status_code == 202
    assert [mail[0] for mail in mails] == [user.email] * 2
    assert browser.get("/auth/me").status_code == 200  # asking changes nothing

    first, second = token_in(mails[0]), token_in(mails[1])
    assert confirm(browser, first).status_code == 204
    assert mails[2][:2] == (user.email, "prontoBadante: password cambiata")
    assert browser.get("/auth/me").status_code == 401
    # Neither the used link nor the other one work any more.
    for token in (first, second):
        assert confirm(browser, token, "a-third-synthetic-password").status_code == 400
    assert login(browser, user.email).status_code == 401
    assert login(browser, user.email, NEW).status_code == 200
    rows = db.scalars(select(AuditLog).where(AuditLog.action == "auth.password_reset_requested"))
    assert all(user.email not in str(row.details) for row in rows)


def test_two_uses_at_the_same_time_change_it_once(browser, user, mails) -> None:
    ask(browser, user.email)
    token = token_in(mails[0])
    with ThreadPoolExecutor(2) as pool:
        codes = pool.map(lambda n: confirm(browser, token, f"{NEW}-{n}").status_code, range(2))
        assert sorted(codes) == [204, 400]


def test_the_link_expires_after_thirty_minutes(browser, user, mails, monkeypatch) -> None:
    ask(browser, user.email)
    token = token_in(mails[0])
    now = password_reset.time()
    monkeypatch.setattr(password_reset, "time", lambda: now + 30 * 60 + 1)
    assert confirm(browser, token).status_code == 400
    monkeypatch.setattr(password_reset, "time", lambda: now + 29 * 60)
    assert confirm(browser, token).status_code == 204


def test_forged_links_are_refused(browser, db, user, admin, mails) -> None:
    ask(browser, user.email)
    subject, expires, signature = token_in(mails[0]).split(".")
    for bad in (
        "",
        "x",
        "a.b.c",
        "é" * 20,
        f"{admin.id}.{expires}.{signature}",
        f"{subject}.{int(expires) + 1}.{signature}",
        f"{subject}.{expires}.{'0' * 64}",
    ):
        assert confirm(browser, bad).status_code == 400, bad
    assert confirm(browser, f"{subject}.{expires}.{signature}", "short").status_code == 422
    assert "zzz" not in confirm(browser, "x", "zzz").text


def test_the_answer_does_not_tell_whether_the_address_exists(browser, user, mails, db) -> None:
    known, unknown = ask(browser, user.email), ask(browser, f"no-{user.email}")
    assert (known.status_code, known.content) == (unknown.status_code, unknown.content)
    assert len(mails) == 1
    # Same limit too.
    for email in (user.email, f"no-{user.email}"):
        assert [ask(browser, email).status_code for _ in range(3)] == [202, 202, 429]
    # The lookup and the email come after the answer, so they do not show in its timing.
    user.is_active = False
    db.merge(user)
    db.commit()
    mails.clear()
    password_reset.send_link(user.email)
    assert mails == []


def test_the_lookup_is_not_part_of_the_answer(browser, user, monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(password_reset, "send_link", calls.append)
    ask(browser, user.email)
    ask(browser, f"no-{user.email}")
    assert calls == [user.email, f"no-{user.email}"]


def test_one_peer_cannot_ask_for_many_addresses(browser, user, monkeypatch) -> None:
    monkeypatch.setattr(password_reset, "_MAX_PER_PEER", 2)
    codes = [ask(browser, f"{n}-{user.email}").status_code for n in range(3)]
    assert codes == [202, 202, 429]


def test_after_the_reset_the_failed_logins_do_not_count(browser, user, mails) -> None:
    for _ in range(5):
        assert login(browser, user.email, "wrong-password").status_code == 401
    assert login(browser, user.email).status_code == 429
    ask(browser, user.email)
    confirm(browser, token_in(mails[0]))
    assert login(browser, user.email, NEW).status_code == 200


def _staff(db, browser, user) -> str:
    """Enrolls `user` as an operator on a remembered browser. Returns the secret."""
    user.role = Role.OPERATOR
    db.merge(user)
    db.commit()
    result = login(browser, user.email)
    uri = browser.post("/auth/totp/setup").json()["otpauth_uri"]
    body = {
        "challenge_token": result.json()["challenge_token"],
        "code": pyotp.parse_uri(uri).now(),
        "remember_device": True,
    }
    assert browser.post("/auth/totp/verify", json=body).status_code == 204
    return uri


def test_the_reset_never_skips_the_second_factor(browser, db, user, mails) -> None:
    _staff(db, browser, user)
    assert login(browser, user.email).json()["requires_totp"] is False  # remembered
    ask(browser, user.email)
    assert confirm(browser, token_in(mails[0])).status_code == 204
    assert browser.get("/auth/me").status_code == 401
    assert login(browser, user.email, NEW).json()["requires_totp"] is True
    # And the old authenticator stays: no new QR code for whoever only reads the emails.
    assert browser.post("/auth/totp/setup").status_code in (401, 403)


@pytest.fixture
def as_admin(admin, db):
    """Sends one request as the admin, with the real session for everybody else."""

    def call(browser, method: str, path: str, **kwargs):
        def loaded(session: Session = Depends(get_session)) -> User:
            return session.get_one(User, admin.id)

        app.dependency_overrides[current_user] = loaded
        try:
            return browser.request(method, path, **kwargs)
        finally:
            app.dependency_overrides.clear()

    return call


def test_a_disabled_account_is_out_at_the_next_request(browser, db, user, mails, as_admin) -> None:
    assert login(browser, user.email).status_code == 200
    ask(browser, user.email)
    path = f"/admin/users/{user.id}/active"
    answer = as_admin(browser, "PUT", path, json={"is_active": False})
    assert (answer.status_code, answer.json()["is_active"]) == (200, False)
    assert browser.get("/auth/me").status_code == 401
    assert login(browser, user.email).status_code == 401
    assert confirm(browser, token_in(mails[0])).status_code == 400
    # Enabled again: a new login works, the old session does not come back.
    for _ in range(2):
        assert as_admin(browser, "PUT", path, json={"is_active": True}).status_code == 200
    assert browser.get("/auth/me").status_code == 401
    assert login(browser, user.email).status_code == 200
    assert browser.get("/auth/me").status_code == 200
    actions = db.scalars(
        select(AuditLog.action)
        .where(AuditLog.entity_id == str(user.id), AuditLog.action.like("admin.%"))
        .order_by(AuditLog.id)
    )
    assert actions.all() == ["admin.user_disabled", "admin.user_enabled"]


def test_a_new_second_factor_after_a_lost_phone(browser, db, user, as_admin) -> None:
    old = _staff(db, browser, user)
    answer = as_admin(browser, "POST", f"/admin/users/{user.id}/totp-reset")
    assert (answer.status_code, answer.json()["totp_enabled"]) == (200, False)
    assert browser.get("/auth/me").status_code == 401
    assert login(browser, user.email).json()["requires_totp"] is True  # not remembered
    new = browser.post("/auth/totp/setup").json()["otpauth_uri"]
    assert pyotp.parse_uri(new).secret != pyotp.parse_uri(old).secret


def test_admins_cannot_lock_themselves_out(browser, admin, user, as_admin) -> None:
    for method, path, body in (
        ("PUT", f"/admin/users/{admin.id}/active", {"is_active": False}),
        ("POST", f"/admin/users/{admin.id}/totp-reset", None),
        ("POST", f"/admin/users/{user.id}/totp-reset", None),  # a caregiver has none
    ):
        assert as_admin(browser, method, path, json=body).status_code == 409
    missing = f"/admin/users/{'0' * 8}-0000-0000-0000-{'0' * 12}/active"
    assert as_admin(browser, "PUT", missing, json={"is_active": False}).status_code == 404


def test_two_admins_cannot_disable_each_other_at_once(browser, db, admin, user) -> None:
    user.role = Role.ADMIN
    db.merge(user)
    db.commit()

    def disable(pair) -> int:
        actor_id, target_id = pair
        with Session(get_engine()) as session:
            actor = session.get_one(User, actor_id)
            try:
                set_user_active(target_id, UserActiveIn(is_active=False), actor, session, None)
            except HTTPException as exc:
                return exc.status_code
            return 200

    with ThreadPoolExecutor(2) as pool:
        codes = sorted(pool.map(disable, [(admin.id, user.id), (user.id, admin.id)]))
    assert codes == [200, 401]


@pytest.mark.parametrize("role", [Role.OPERATOR, Role.CAREGIVER])
def test_only_admins_change_accounts(client, as_role, user, role) -> None:
    as_role(role)
    path = f"/admin/users/{user.id}"
    assert client.put(f"{path}/active", json={"is_active": False}).status_code == 403
    assert client.post(f"{path}/totp-reset").status_code == 403

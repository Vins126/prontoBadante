"""C2: family session cookie, status view and OTP (spec C2, issue #13)."""

import base64
import json
import logging
import os
import re
import uuid
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import Session, sessionmaker

from app import mail
from app.db import get_session
from app.families import otp as family_otp
from app.families.service import REQUEST_STATUS_LABELS_IT
from app.families.tokens import (
    FAMILY_COOKIE,
    create_family_token,
    issue_family_session,
    verify_family_session_token,
)
from app.main import app
from app.models import AuditLog, CareRecipient, CareRequest, Municipality, Requester
from app.models.enums import (
    AvailabilityType,
    FunctionalNeed,
    Relationship,
    RequestStatus,
    Role,
)
from app.routers import family as family_router

pytestmark = pytest.mark.db

API = Path(__file__).resolve().parents[1]
ROOT = API.parent


@pytest.fixture(scope="session")
def migrated_db() -> None:
    cfg = Config(str(API / "alembic.ini"))
    cfg.set_main_option("script_location", str(API / "migrations"))
    command.upgrade(cfg, "head")


@pytest.fixture
def family_db(migrated_db: None) -> Iterator[sessionmaker[Session]]:
    engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as session:
        for model in (AuditLog, CareRequest, CareRecipient, Requester):
            session.execute(delete(model))
        session.merge(
            Municipality(
                istat_code="037006",
                name="Bologna",
                province="BO",
                region="Emilia-Romagna",
                cap="40100",
                lat=44.49,
                lon=11.34,
            )
        )
        session.commit()

    def override_get_session() -> Iterator[Session]:
        with factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session
    try:
        yield factory
    finally:
        app.dependency_overrides.pop(get_session, None)
        engine.dispose()


@pytest.fixture
def browser() -> Iterator[TestClient]:
    family_router.rate_limiter.clear()
    with TestClient(app, base_url="https://testserver") as client:
        yield client
    family_router.rate_limiter.clear()


@pytest.fixture
def sent_emails(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str, str]]:
    emails: list[tuple[str, str, str]] = []

    def fake_send_email(to: str, subject: str, body_text: str) -> None:
        emails.append((to, subject, body_text))

    monkeypatch.setattr(mail, "send_email", fake_send_email)
    return emails


def make_request(
    factory: sessionmaker[Session],
    *,
    status: RequestStatus = RequestStatus.SUBMITTED,
    email: str | None = None,
) -> uuid.UUID:
    now = datetime.now(UTC)
    requester = Requester(
        first_name="Giulia",
        last_name="Esempio",
        email=email or f"family-{uuid.uuid4()}@example.org",
        phone="+39 000 0000000",
        relationship_to_recipient=Relationship.CHILD,
    )
    recipient = CareRecipient(
        requester=requester,
        first_name="Maria",
        birth_year=1940,
        municipality_code="037006",
        functional_needs=[FunctionalNeed.COOKING],
        languages=["it"],
    )
    care_request = CareRequest(
        requester=requester,
        care_recipient=recipient,
        status=status,
        care_type=AvailabilityType.DAY,
        weekdays=[1, 3],
        start_time=time(9, 0),
        end_time=time(13, 0),
        start_date=date(2027, 2, 1),
        free_text="testo sintetico da non mostrare",
        consent_declared_at=now,
        created_at=now,
        updated_at=now,
    )
    with factory() as session:
        session.add(care_request)
        session.commit()
        return care_request.id


def open_session(client: TestClient, request_id: uuid.UUID) -> str:
    response = client.post("/family/session", json={"token": create_family_token(request_id)})
    assert response.status_code == 204, response.text
    return client.cookies[FAMILY_COOKIE]


def request_otp(client: TestClient, sent_emails: list[tuple[str, str, str]]) -> str:
    before = len(sent_emails)
    response = client.post("/family/otp")
    assert response.status_code == 202, response.text
    assert len(sent_emails) == before + 1
    match = re.search(r"\b(\d{6})\b", sent_emails[-1][2])
    assert match is not None
    return match.group(1)


def wrong_code(code: str) -> str:
    return "000000" if code != "000000" else "111111"


def audit_events(factory: sessionmaker[Session], request_id: uuid.UUID) -> list[AuditLog]:
    with factory() as session:
        return list(
            session.scalars(
                select(AuditLog).where(AuditLog.entity_id == str(request_id)).order_by(AuditLog.id)
            ).all()
        )


def test_valid_token_opens_session_and_status_is_visible(
    browser: TestClient, family_db: sessionmaker[Session]
) -> None:
    request_id = make_request(family_db)

    response = browser.post("/family/session", json={"token": create_family_token(request_id)})

    assert response.status_code == 204
    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"{FAMILY_COOKIE}=")
    for attribute in ("httponly", "secure", "samesite=lax", "max-age=604800", "path=/"):
        assert attribute in cookie.lower().split("; ")
    assert response.headers["cache-control"] == "no-store"
    claims = verify_family_session_token(browser.cookies[FAMILY_COOKIE])
    assert claims.request_id == request_id
    assert claims.otp_verified is False
    assert claims.expires_at - claims.issued_at == timedelta(days=7)

    status = browser.get("/family/request")
    assert status.status_code == 200
    body = status.json()
    assert set(body) == {"id", "status", "status_label_it", "updated_at"}
    assert body["id"] == str(request_id)
    assert body["status"] == "submitted"
    assert body["status_label_it"] == "Ricevuta"
    # Status only: no names, contacts or free text leak into the view.
    for secret in ("Giulia", "Esempio", "Maria", "example.org", "testo sintetico"):
        assert secret not in status.text


def test_magic_link_token_is_reusable_until_expiry(
    browser: TestClient, family_db: sessionmaker[Session]
) -> None:
    request_id = make_request(family_db)
    token = create_family_token(request_id)

    first = browser.post("/family/session", json={"token": token})
    first_cookie = browser.cookies[FAMILY_COOKIE]
    with TestClient(app, base_url="https://testserver") as other:
        second = other.post("/family/session", json={"token": token})
        assert second.status_code == 204
        # A fresh session each time, not the same cookie handed out again.
        assert other.cookies[FAMILY_COOKIE] != first_cookie
        assert other.get("/family/request").json()["id"] == str(request_id)
    assert first.status_code == 204
    assert browser.get("/family/request").json()["id"] == str(request_id)


@pytest.mark.parametrize(
    "make_token",
    [
        lambda request_id: create_family_token(
            request_id, now=datetime.now(UTC) - timedelta(days=8)
        ),
        lambda request_id: create_family_token(request_id)[:-2] + "xx",
        lambda _request_id: "not-a-token",
        lambda _request_id: "",
        lambda _request_id: "x" * 100_000,
        lambda _request_id: create_family_token(uuid.uuid4()),
    ],
    ids=["expired", "tampered", "malformed", "empty", "huge", "unknown-request"],
)
def test_expired_or_tampered_token_is_401(
    browser: TestClient, family_db: sessionmaker[Session], make_token
) -> None:
    request_id = make_request(family_db)
    token = make_token(request_id)

    response = browser.post("/family/session", json={"token": token})

    assert response.status_code == 401
    assert FAMILY_COOKIE not in browser.cookies
    assert len(response.content) < 500
    if token:
        assert token not in response.text


def test_session_token_cannot_be_used_as_magic_link_and_vice_versa(
    browser: TestClient, family_db: sessionmaker[Session]
) -> None:
    request_id = make_request(family_db)
    session_token, _claims = issue_family_session(request_id)

    assert browser.post("/family/session", json={"token": session_token}).status_code == 401
    browser.cookies.set(FAMILY_COOKIE, create_family_token(request_id))
    assert browser.get("/family/request").status_code == 401


def test_missing_or_expired_cookie_is_401_everywhere(
    browser: TestClient, family_db: sessionmaker[Session], sent_emails
) -> None:
    request_id = make_request(family_db)

    assert browser.get("/family/request").status_code == 401
    assert browser.post("/family/otp").status_code == 401
    assert browser.post("/family/otp/verify", json={"code": "123456"}).status_code == 401
    assert sent_emails == []

    expired, _claims = issue_family_session(request_id, now=datetime.now(UTC) - timedelta(days=8))
    browser.cookies.set(FAMILY_COOKIE, expired)
    assert browser.get("/family/request").status_code == 401
    assert browser.post("/family/otp").status_code == 401


def test_cookie_of_request_a_cannot_read_request_b(
    browser: TestClient, family_db: sessionmaker[Session]
) -> None:
    request_a = make_request(family_db, status=RequestStatus.SUBMITTED)
    request_b = make_request(family_db, status=RequestStatus.PLACED)
    cookie_a = open_session(browser, request_a)

    body = browser.get("/family/request").json()
    assert body["id"] == str(request_a)
    assert body["status_label_it"] == "Ricevuta"

    # Rewriting the payload to name request B breaks the signature.
    payload_part, signature = cookie_a.split(".", maxsplit=1)
    payload = json.loads(base64.urlsafe_b64decode(payload_part + "=="))
    payload["request_id"] = str(request_b)
    forged_part = base64.urlsafe_b64encode(json.dumps(payload).encode()).rstrip(b"=").decode()
    browser.cookies.clear()
    browser.cookies.set(FAMILY_COOKIE, f"{forged_part}.{signature}")
    assert browser.get("/family/request").status_code == 401

    # The staff cookie name does not authenticate a family either.
    browser.cookies.clear()
    browser.cookies.set("pb_session", cookie_a)
    assert browser.get("/family/request").status_code == 401


def test_staff_role_and_family_cookie_do_not_cross_over(
    browser: TestClient, family_db: sessionmaker[Session], as_role
) -> None:
    request_id = make_request(family_db)
    as_role(Role.OPERATOR)
    assert browser.get("/family/request").status_code == 401

    app.dependency_overrides.clear()
    # Restore the DB override that clearing removed.
    factory = family_db

    def override_get_session() -> Iterator[Session]:
        with factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session
    open_session(browser, request_id)
    assert browser.get("/auth/me").status_code == 401


def test_status_labels_match_the_web_labels(
    browser: TestClient, family_db: sessionmaker[Session]
) -> None:
    labels_ts = (ROOT / "web" / "src" / "lib" / "labels.ts").read_text(encoding="utf-8")
    web_labels = dict(re.findall(r'^\s{2}(\w+): "([^"]+)",$', labels_ts, flags=re.MULTILINE))
    assert {status.value: label for status, label in REQUEST_STATUS_LABELS_IT.items()} == {
        status.value: web_labels[status.value] for status in RequestStatus
    }

    request_id = make_request(family_db)
    open_session(browser, request_id)
    for status in RequestStatus:
        with family_db() as session:
            care_request = session.get(CareRequest, request_id)
            assert care_request is not None
            care_request.status = status
            session.commit()
        body = browser.get("/family/request").json()
        assert body["status"] == status.value
        assert body["status_label_it"] == web_labels[status.value]


def test_otp_correct_within_ten_minutes_sets_the_session_flag(
    browser: TestClient,
    family_db: sessionmaker[Session],
    sent_emails: list[tuple[str, str, str]],
    caplog: pytest.LogCaptureFixture,
) -> None:
    request_id = make_request(family_db, email="famiglia@example.org")
    open_session(browser, request_id)
    cookie_before = browser.cookies[FAMILY_COOKIE]

    with caplog.at_level(logging.INFO):
        code = request_otp(browser, sent_emails)

    to, subject, body = sent_emails[-1]
    assert to == "famiglia@example.org"
    assert "codice di verifica" in subject
    assert code in body
    assert "10 minuti" in body
    # The code and the recipient stay out of the logs.
    assert code not in caplog.text
    assert "famiglia@example.org" not in caplog.text

    events = audit_events(family_db, request_id)
    assert [event.action for event in events] == ["family.otp_sent"]
    details = events[0].details or {}
    assert details["code_hash"] != code
    assert code not in json.dumps(details)
    assert "famiglia@example.org" not in json.dumps(details)
    assert details["expires_at"] - details["sent_at"] == 600

    response = browser.post("/family/otp/verify", json={"code": code})
    assert response.status_code == 204
    assert browser.cookies[FAMILY_COOKIE] != cookie_before
    claims = verify_family_session_token(browser.cookies[FAMILY_COOKIE])
    assert claims.otp_verified is True
    # The status page lasts as long as the link; a verified code only two hours.
    assert claims.expires_at <= datetime.now(UTC) + timedelta(hours=2)
    assert claims.request_id == request_id
    assert browser.get("/family/request").status_code == 200

    # The same code cannot be used twice.
    assert browser.post("/family/otp/verify", json={"code": code}).status_code == 401
    actions = [event.action for event in audit_events(family_db, request_id)]
    assert actions == ["family.otp_sent", "family.otp_verified"]


def test_new_session_does_not_inherit_the_otp_flag(
    browser: TestClient,
    family_db: sessionmaker[Session],
    sent_emails: list[tuple[str, str, str]],
) -> None:
    request_id = make_request(family_db)
    open_session(browser, request_id)
    code = request_otp(browser, sent_emails)
    assert browser.post("/family/otp/verify", json={"code": code}).status_code == 204
    assert verify_family_session_token(browser.cookies[FAMILY_COOKIE]).otp_verified is True

    open_session(browser, request_id)
    assert verify_family_session_token(browser.cookies[FAMILY_COOKIE]).otp_verified is False


def test_otp_wrong_five_times_locks_the_code(
    browser: TestClient,
    family_db: sessionmaker[Session],
    sent_emails: list[tuple[str, str, str]],
) -> None:
    request_id = make_request(family_db)
    open_session(browser, request_id)
    code = request_otp(browser, sent_emails)

    for _ in range(5):
        response = browser.post("/family/otp/verify", json={"code": wrong_code(code)})
        assert response.status_code == 401
        assert code not in response.text
    # Even the right code is refused now.
    assert browser.post("/family/otp/verify", json={"code": code}).status_code == 401

    actions = [event.action for event in audit_events(family_db, request_id)]
    assert actions == ["family.otp_sent"] + ["family.otp_failed"] * 5

    # A fresh code can be requested and works.
    new_code = request_otp(browser, sent_emails)
    assert browser.post("/family/otp/verify", json={"code": new_code}).status_code == 204


def test_otp_expires_after_ten_minutes(
    browser: TestClient,
    family_db: sessionmaker[Session],
    sent_emails: list[tuple[str, str, str]],
) -> None:
    request_id = make_request(family_db)
    open_session(browser, request_id)
    code = request_otp(browser, sent_emails)

    with family_db() as session:
        event = session.scalars(select(AuditLog).where(AuditLog.action == "family.otp_sent")).one()
        details = dict(event.details or {})
        details["expires_at"] = int(datetime.now(UTC).timestamp()) - 1
        event.details = details
        session.commit()

    assert browser.post("/family/otp/verify", json={"code": code}).status_code == 401


def test_otp_verify_without_a_code_sent_is_401(
    browser: TestClient, family_db: sessionmaker[Session]
) -> None:
    request_id = make_request(family_db)
    open_session(browser, request_id)
    assert browser.post("/family/otp/verify", json={"code": "123456"}).status_code == 401


def test_otp_of_request_a_cannot_verify_in_session_b(
    browser: TestClient,
    family_db: sessionmaker[Session],
    sent_emails: list[tuple[str, str, str]],
) -> None:
    request_a = make_request(family_db)
    request_b = make_request(family_db)
    open_session(browser, request_a)
    code_a = request_otp(browser, sent_emails)

    with TestClient(app, base_url="https://testserver") as other:
        open_session(other, request_b)
        assert other.post("/family/otp/verify", json={"code": code_a}).status_code == 401

    # The attempt from B neither consumed nor locked A's code.
    assert browser.post("/family/otp/verify", json={"code": code_a}).status_code == 204


def test_new_otp_supersedes_the_previous_one(
    browser: TestClient,
    family_db: sessionmaker[Session],
    sent_emails: list[tuple[str, str, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    codes = iter(["123456", "654321"])
    monkeypatch.setattr(family_otp, "_generate_code", lambda: next(codes))
    request_id = make_request(family_db)
    open_session(browser, request_id)

    assert request_otp(browser, sent_emails) == "123456"
    assert request_otp(browser, sent_emails) == "654321"
    assert browser.post("/family/otp/verify", json={"code": "123456"}).status_code == 401
    assert browser.post("/family/otp/verify", json={"code": "654321"}).status_code == 204


@pytest.mark.parametrize(
    "code",
    ["", "12345", "1234567", "abcdef", "12\x00456", "1" * 100_000],
    ids=["empty", "short", "long", "letters", "nul", "huge"],
)
def test_malformed_otp_codes_are_422_without_echo_and_do_not_count(
    browser: TestClient,
    family_db: sessionmaker[Session],
    sent_emails: list[tuple[str, str, str]],
    code: str,
) -> None:
    request_id = make_request(family_db)
    open_session(browser, request_id)
    real_code = request_otp(browser, sent_emails)

    response = browser.post("/family/otp/verify", json={"code": code})

    assert response.status_code == 422
    assert len(response.content) < 500
    if code:
        assert code not in response.text
    assert "input" not in response.json()["detail"][0]
    # Validation failures are not attempts: the real code still works.
    assert browser.post("/family/otp/verify", json={"code": real_code}).status_code == 204


def test_unicode_digit_otp_is_a_wrong_code_not_a_bypass(
    browser: TestClient,
    family_db: sessionmaker[Session],
    sent_emails: list[tuple[str, str, str]],
) -> None:
    request_id = make_request(family_db)
    open_session(browser, request_id)
    code = request_otp(browser, sent_emails)
    arabic_digits = code.translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))

    assert browser.post("/family/otp/verify", json={"code": arabic_digits}).status_code == 401
    assert browser.post("/family/otp/verify", json={"code": code}).status_code == 204


def test_otp_sends_are_capped_per_request(
    browser: TestClient,
    family_db: sessionmaker[Session],
    sent_emails: list[tuple[str, str, str]],
) -> None:
    request_id = make_request(family_db)
    open_session(browser, request_id)

    code = ""
    for _ in range(family_otp.MAX_SENDS_PER_HOUR):
        code = request_otp(browser, sent_emails)
    response = browser.post("/family/otp")
    assert response.status_code == 429
    assert int(response.headers["retry-after"]) > 0
    # The last code sent is still usable.
    assert browser.post("/family/otp/verify", json={"code": code}).status_code == 204


def test_otp_delivery_failure_still_answers_202_without_leaking_the_code(
    browser: TestClient,
    family_db: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    captured: dict[str, str] = {}

    class FailingSender:
        def send(self, *, care_request_id, email, phone, code) -> None:
            captured["code"] = code
            captured["email"] = email
            raise OSError("SMTP unavailable")

    app.dependency_overrides[family_otp.get_otp_sender] = lambda: FailingSender()
    try:
        request_id = make_request(family_db, email="famiglia@example.org")
        open_session(browser, request_id)
        with caplog.at_level(logging.INFO):
            response = browser.post("/family/otp")
    finally:
        app.dependency_overrides.pop(family_otp.get_otp_sender, None)

    assert response.status_code == 202
    assert captured["code"] not in response.text
    assert captured["code"] not in caplog.text
    assert captured["email"] not in caplog.text


def test_concurrent_wrong_otp_attempts_stop_at_five(
    browser: TestClient,
    family_db: sessionmaker[Session],
    sent_emails: list[tuple[str, str, str]],
) -> None:
    request_id = make_request(family_db)
    cookie = open_session(browser, request_id)
    code = request_otp(browser, sent_emails)

    def attempt() -> int:
        with TestClient(app, base_url="https://testserver") as client:
            client.cookies.set(FAMILY_COOKIE, cookie)
            return client.post("/family/otp/verify", json={"code": wrong_code(code)}).status_code

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(lambda _i: attempt(), range(10)))

    assert results == [401] * 10
    actions = [event.action for event in audit_events(family_db, request_id)]
    assert actions.count("family.otp_failed") == 5
    assert browser.post("/family/otp/verify", json={"code": code}).status_code == 401


def test_concurrent_correct_otp_verifies_exactly_once(
    browser: TestClient,
    family_db: sessionmaker[Session],
    sent_emails: list[tuple[str, str, str]],
) -> None:
    request_id = make_request(family_db)
    cookie = open_session(browser, request_id)
    code = request_otp(browser, sent_emails)

    def attempt() -> int:
        with TestClient(app, base_url="https://testserver") as client:
            client.cookies.set(FAMILY_COOKIE, cookie)
            return client.post("/family/otp/verify", json={"code": code}).status_code

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(lambda _i: attempt(), range(5)))

    assert sorted(results) == [204, 401, 401, 401, 401]
    actions = [event.action for event in audit_events(family_db, request_id)]
    assert actions.count("family.otp_verified") == 1


def test_validation_errors_do_not_echo_token_or_email(
    browser: TestClient, family_db: sessionmaker[Session], caplog: pytest.LogCaptureFixture
) -> None:
    make_request(family_db)
    with caplog.at_level(logging.INFO):
        nul_token = browser.post("/family/session", json={"token": "abc\x00def"})
        missing = browser.post("/family/session", json={})
        bad_email = browser.post("/family/magic-link", json={"email": "famiglia@privato"})

    for response in (nul_token, missing, bad_email):
        assert response.status_code == 422
        assert "input" not in response.json()["detail"][0]
    assert "abc" not in nul_token.text
    assert "privato" not in bad_email.text
    assert "privato" not in caplog.text


def test_query_params_and_body_cannot_redirect_the_session_or_otp(
    browser: TestClient,
    family_db: sessionmaker[Session],
    sent_emails: list[tuple[str, str, str]],
) -> None:
    request_a = make_request(family_db, email="famiglia-a@example.org")
    request_b = make_request(family_db, email="famiglia-b@example.org")
    open_session(browser, request_a)

    body = browser.get(f"/family/request?request_id={request_b}").json()
    assert body["id"] == str(request_a)

    response = browser.post(
        "/family/otp",
        json={"email": "attaccante@example.org", "request_id": str(request_b)},
    )
    assert response.status_code == 202
    assert response.json() is None
    assert response.headers["cache-control"] == "no-store"
    assert [email[0] for email in sent_emails] == ["famiglia-a@example.org"]


def test_concurrent_otp_sends_stop_at_the_hourly_cap(
    browser: TestClient,
    family_db: sessionmaker[Session],
    sent_emails: list[tuple[str, str, str]],
) -> None:
    request_id = make_request(family_db)
    cookie = open_session(browser, request_id)

    def attempt() -> int:
        with TestClient(app, base_url="https://testserver") as client:
            client.cookies.set(FAMILY_COOKIE, cookie)
            return client.post("/family/otp").status_code

    with ThreadPoolExecutor(max_workers=15) as pool:
        results = list(pool.map(lambda _i: attempt(), range(15)))

    assert results.count(202) == family_otp.MAX_SENDS_PER_HOUR
    assert results.count(429) == 15 - family_otp.MAX_SENDS_PER_HOUR
    assert len(sent_emails) == family_otp.MAX_SENDS_PER_HOUR

    # A brand-new session for the same request does not reset the cap.
    open_session(browser, request_id)
    assert browser.post("/family/otp").status_code == 429


def test_otp_code_with_leading_zeros(
    browser: TestClient,
    family_db: sessionmaker[Session],
    sent_emails: list[tuple[str, str, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(family_otp, "_generate_code", lambda: "001234")
    request_id = make_request(family_db)
    open_session(browser, request_id)

    assert request_otp(browser, sent_emails) == "001234"
    assert browser.post("/family/otp/verify", json={"code": "001234"}).status_code == 204


def test_huge_cookie_and_deleted_request_are_401(
    browser: TestClient, family_db: sessionmaker[Session]
) -> None:
    request_id = make_request(family_db)
    browser.cookies.set(FAMILY_COOKIE, "x" * 100_000)
    assert browser.get("/family/request").status_code == 401

    browser.cookies.clear()
    open_session(browser, request_id)
    with family_db() as session:
        session.execute(delete(CareRequest).where(CareRequest.id == request_id))
        session.commit()
    assert browser.get("/family/request").status_code == 401
    assert browser.post("/family/otp").status_code == 401


def test_family_link_opens_over_plain_http_on_localhost(
    family_db: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    """This client, like Safari, does not send `Secure` cookies over HTTP."""
    from app.config import get_settings
    from app.routers import family

    settings = get_settings().model_copy(update={"web_base_url": "http://localhost:3100"})
    monkeypatch.setattr(family, "get_settings", lambda: settings)
    request_id = make_request(family_db)
    with TestClient(app, base_url="http://testserver") as plain:
        token = create_family_token(request_id)
        assert plain.post("/family/session", json={"token": token}).status_code == 204
        assert plain.get("/family/request").status_code == 200

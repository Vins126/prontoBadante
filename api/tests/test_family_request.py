"""C1: family request submission, validation, magic link and rate limits."""

import copy
import csv
import json
import os
import re
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from itertools import count
from pathlib import Path
from typing import Any
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import pytest
from alembic import command
from alembic.config import Config
from fastapi import BackgroundTasks
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, select, update
from sqlalchemy.orm import Session, sessionmaker

from app import mail
from app.db import get_session
from app.families import service
from app.families.tokens import (
    InvalidFamilyTokenError,
    create_family_token,
    verify_family_token,
)
from app.main import app
from app.models import (
    AuditLog,
    CallbackRequest,
    CareRecipient,
    CareRequest,
    LlmCall,
    Match,
    MatchCandidate,
    Municipality,
    Requester,
)
from app.models.enums import RequestStatus
from app.routers import family as family_router
from app.schemas.requests import CareRequestIn, MagicLinkIn
from app.synthetic import load as synthetic_load

ROOT = Path(__file__).resolve().parents[2]
API = Path(__file__).resolve().parents[1]
REQUEST_FIXTURES: list[dict[str, Any]] = json.loads(
    (ROOT / "fixtures" / "requests.json").read_text(encoding="utf-8")
)


@pytest.fixture(autouse=True)
def fixed_submission_day() -> Iterator[None]:
    # Midnight on 15 January in Rome, still the previous day in UTC.
    with patch.object(service, "datetime") as clock:
        # Preserve submission order for the latest-request magic link.
        start = datetime(2027, 1, 14, 23, tzinfo=UTC)
        clock.now.side_effect = (start + timedelta(seconds=i) for i in count())
        yield


@pytest.fixture(autouse=True)
def clear_rate_limiter() -> Iterator[None]:
    family_router.rate_limiter.clear()
    yield
    family_router.rate_limiter.clear()


@pytest.fixture
def sent_emails(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str, str]]:
    emails: list[tuple[str, str, str]] = []

    def fake_send_email(to: str, subject: str, body_text: str) -> None:
        emails.append((to, subject, body_text))

    monkeypatch.setattr(service, "send_email", fake_send_email)
    return emails


@pytest.fixture(scope="session")
def migrated_db() -> None:
    cfg = Config(str(API / "alembic.ini"))
    cfg.set_main_option("script_location", str(API / "migrations"))
    command.upgrade(cfg, "head")


@pytest.fixture
def family_db(migrated_db: None) -> Iterator[sessionmaker[Session]]:
    database_url = os.environ["DATABASE_URL"]
    engine = create_engine(database_url, pool_pre_ping=True)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    with factory() as session:
        session.execute(update(Match).values(selected_candidate_id=None))  # points back
        for model in (
            LlmCall,
            MatchCandidate,
            Match,
            AuditLog,
            CareRequest,
            CareRecipient,
            Requester,
        ):
            session.execute(delete(model))
        municipalities = API / "app" / "data" / "municipalities_demo.csv"
        with municipalities.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                session.merge(
                    Municipality(
                        istat_code=row["istat_code"],
                        name=row["name"],
                        province=row["province"],
                        region=row["region"],
                        cap=row["cap"],
                        lat=float(row["lat"]),
                        lon=float(row["lon"]),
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


def payload(index: int = 0) -> dict[str, Any]:
    return copy.deepcopy(REQUEST_FIXTURES[index])


def live_in_payload() -> dict[str, Any]:
    return copy.deepcopy(next(row for row in REQUEST_FIXTURES if row["care_type"] == "live_in"))


def token_from_email(body: str) -> str:
    match = re.search(r"https?://\S+", body)
    assert match is not None
    query = parse_qs(urlparse(match.group(0)).query)
    return query["token"][0]


def submit(client: TestClient, body: dict[str, Any]) -> dict[str, Any]:
    response = client.post("/family/requests", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def test_all_fixture_requests_match_the_schema() -> None:
    assert len(REQUEST_FIXTURES) == 30
    for row in REQUEST_FIXTURES:
        CareRequestIn.model_validate(row)


def test_synthetic_loader_reuses_the_family_service_mapper() -> None:
    assert synthetic_load.request_from_form is service.request_from_form


@pytest.mark.db
def test_the_full_form_replaces_a_callback_from_the_same_phone(
    client: TestClient,
    family_db: sessionmaker[Session],
    sent_emails: list[tuple[str, str, str]],
) -> None:
    for phone in ("000 1234567", "000 7654321"):
        left = client.post("/family/callbacks", json={"first_name": "Rosa", "phone": phone})
        assert left.status_code == 204
    body = payload()
    body["requester"]["phone"] = "+39 000 1234567"
    submit(client, body)
    with family_db() as session:
        assert session.scalars(select(CallbackRequest.phone)).all() == ["+390007654321"]


@pytest.mark.db
@pytest.mark.parametrize("index", range(10))
def test_first_ten_fixture_requests_are_accepted(
    client: TestClient,
    family_db: sessionmaker[Session],
    sent_emails: list[tuple[str, str, str]],
    index: int,
) -> None:
    body = payload(index)
    created = submit(client, body)

    assert created["status"] == RequestStatus.SUBMITTED.value
    request_id = uuid.UUID(created["id"])
    assert len(sent_emails) == 1
    to, _subject, email_body = sent_emails[0]
    assert to == body["requester"]["email"]
    assert verify_family_token(token_from_email(email_body)) == request_id

    with family_db() as session:
        care_request = session.get(CareRequest, request_id)
        assert care_request is not None
        assert care_request.status is RequestStatus.SUBMITTED
        assert care_request.consent_declared_at is not None
        audit = session.scalars(select(AuditLog).where(AuditLog.entity_id == str(request_id))).one()
        assert audit.actor_kind == "family"
        assert audit.action == "request.submitted"
        assert audit.entity_type == "care_request"


@pytest.mark.db
@pytest.mark.parametrize(
    "mutate",
    [
        lambda body: body.update(consent_health_data=False),
        lambda body: body["care_recipient"].update(municipality_code="999999"),
        lambda body: body["schedule"].update(end_time=None),
        lambda body: body["period"].update(end="2020-01-01"),
    ],
    ids=["missing-consent", "unknown-municipality", "missing-end-time", "period-reversed"],
)
def test_invalid_requests_are_rejected_with_422(
    client: TestClient,
    family_db: sessionmaker[Session],
    sent_emails: list[tuple[str, str, str]],
    mutate: Any,
) -> None:
    body = payload()
    mutate(body)

    response = client.post("/family/requests", json=body)

    assert response.status_code == 422
    assert sent_emails == []
    with family_db() as session:
        assert session.scalars(select(CareRequest)).all() == []


@pytest.mark.db
@pytest.mark.parametrize(
    "mutate",
    [
        lambda body: body.update(private_room_available=None),
        lambda body: body["schedule"].update(end_time="18:00"),
    ],
    ids=["missing-room-info", "live-in-with-end-time"],
)
def test_invalid_live_in_requests_are_rejected_with_422(
    client: TestClient,
    family_db: sessionmaker[Session],
    sent_emails: list[tuple[str, str, str]],
    mutate: Any,
) -> None:
    body = live_in_payload()
    mutate(body)

    response = client.post("/family/requests", json=body)

    assert response.status_code == 422
    assert sent_emails == []


@pytest.mark.db
def test_email_is_sent_through_smtp_with_a_decodable_magic_link(
    client: TestClient,
    family_db: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent_messages: list[Any] = []

    class FakeSmtp:
        def __init__(self, host: str, port: int, timeout: int) -> None:
            assert host
            assert port > 0
            assert timeout > 0

        def __enter__(self) -> "FakeSmtp":
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def send_message(self, message: Any) -> None:
            sent_messages.append(message)

    monkeypatch.setattr(service, "send_email", mail.send_email)
    monkeypatch.setattr(mail.smtplib, "SMTP", FakeSmtp)
    body = payload()
    created = submit(client, body)

    assert len(sent_messages) == 1
    message = sent_messages[0]
    assert message["To"] == body["requester"]["email"]
    assert message["Subject"] == "Il tuo link personale prontoBadante"
    email_body = message.get_content()
    assert "/richiesta/stato?token=" in email_body
    assert verify_family_token(token_from_email(email_body)) == uuid.UUID(created["id"])
    # The email must not carry health-related form data.
    assert body["care_recipient"]["first_name"] not in email_body
    assert body["free_text"] not in email_body
    for need in body["care_recipient"]["functional_needs"]:
        assert need not in email_body


@pytest.mark.db
def test_magic_link_for_unknown_email_returns_202_and_sends_nothing(
    client: TestClient,
    family_db: sessionmaker[Session],
    sent_emails: list[tuple[str, str, str]],
) -> None:
    response = client.post("/family/magic-link", json={"email": "unknown@example.org"})

    assert response.status_code == 202
    assert sent_emails == []


@pytest.mark.db
def test_magic_link_resends_to_the_latest_open_request_case_insensitively(
    client: TestClient,
    family_db: sessionmaker[Session],
    sent_emails: list[tuple[str, str, str]],
) -> None:
    first = payload()
    submit(client, first)
    second = payload(1)
    second["requester"]["email"] = first["requester"]["email"]
    latest = submit(client, second)
    sent_emails.clear()

    response = client.post(
        "/family/magic-link",
        json={"email": first["requester"]["email"].upper()},
    )

    assert response.status_code == 202
    assert len(sent_emails) == 1
    assert sent_emails[0][0] == first["requester"]["email"]
    assert verify_family_token(token_from_email(sent_emails[0][2])) == uuid.UUID(latest["id"])


@pytest.mark.db
@pytest.mark.parametrize("status", [RequestStatus.CLOSED, RequestStatus.CANCELLED])
def test_magic_link_does_not_resend_for_a_closed_request(
    client: TestClient,
    family_db: sessionmaker[Session],
    sent_emails: list[tuple[str, str, str]],
    status: RequestStatus,
) -> None:
    body = payload()
    created = submit(client, body)
    with family_db() as session:
        care_request = session.get(CareRequest, uuid.UUID(created["id"]))
        assert care_request is not None
        care_request.status = status
        session.commit()
    sent_emails.clear()

    response = client.post("/family/magic-link", json={"email": body["requester"]["email"]})

    assert response.status_code == 202
    assert sent_emails == []


@pytest.mark.db
def test_magic_link_is_rate_limited_per_ip(
    client: TestClient,
    family_db: sessionmaker[Session],
    sent_emails: list[tuple[str, str, str]],
) -> None:
    for _ in range(10):
        response = client.post("/family/magic-link", json={"email": "unknown@example.org"})
        assert response.status_code == 202

    response = client.post("/family/magic-link", json={"email": "unknown@example.org"})

    assert response.status_code == 429
    assert response.headers["retry-after"]
    assert sent_emails == []


@pytest.mark.db
def test_family_requests_are_rate_limited_per_ip(
    client: TestClient,
    family_db: sessionmaker[Session],
    sent_emails: list[tuple[str, str, str]],
) -> None:
    for _ in range(10):
        submit(client, payload())

    response = client.post("/family/requests", json=payload())

    assert response.status_code == 429
    assert len(sent_emails) == 10


@pytest.mark.db
def test_request_is_kept_when_the_first_email_fails(
    client: TestClient,
    family_db: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def failing_send_email(to: str, subject: str, body_text: str) -> None:
        raise OSError("SMTP unavailable")

    monkeypatch.setattr(service, "send_email", failing_send_email)
    created = submit(client, payload())

    assert "richiedilo di nuovo" in created["message_it"]
    with family_db() as session:
        assert session.get(CareRequest, uuid.UUID(created["id"])) is not None


@pytest.mark.db
def test_magic_link_still_returns_202_when_email_fails(
    client: TestClient,
    family_db: sessionmaker[Session],
    sent_emails: list[tuple[str, str, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    body = payload()
    submit(client, body)

    def failing_send_email(to: str, subject: str, body_text: str) -> None:
        raise OSError("SMTP unavailable")

    monkeypatch.setattr(service, "send_email", failing_send_email)
    response = client.post("/family/magic-link", json={"email": body["requester"]["email"]})

    assert response.status_code == 202


def test_family_token_round_trip_and_expiry() -> None:
    request_id = uuid.uuid4()
    issued_at = datetime(2026, 12, 15, tzinfo=UTC)
    token = create_family_token(request_id, now=issued_at, secret="test-secret")

    assert verify_family_token(token, now=issued_at, secret="test-secret") == request_id
    assert (
        verify_family_token(
            token,
            now=issued_at + timedelta(days=7) - timedelta(seconds=1),
            secret="test-secret",
        )
        == request_id
    )
    with pytest.raises(InvalidFamilyTokenError):
        verify_family_token(
            token,
            now=issued_at + timedelta(days=7),
            secret="test-secret",
        )


def test_family_token_rejects_tampering_and_wrong_secret() -> None:
    token = create_family_token(uuid.uuid4(), secret="test-secret")
    payload_part, signature = token.split(".", maxsplit=1)
    tampered = f"{payload_part}.{'A' if signature[0] != 'A' else 'B'}{signature[1:]}"

    with pytest.raises(InvalidFamilyTokenError):
        verify_family_token(tampered, secret="test-secret")
    with pytest.raises(InvalidFamilyTokenError):
        verify_family_token(token, secret="another-secret")
    with pytest.raises(InvalidFamilyTokenError):
        verify_family_token("not-a-token", secret="test-secret")


@pytest.mark.db
@pytest.mark.parametrize(
    "mutate",
    [
        lambda body: body.update(free_text="a\x00b"),
        lambda body: body["schedule"].update(start_time=None),
        lambda body: body["schedule"].update(start_time="13:00", end_time="13:00"),
    ],
    ids=["nul", "missing-start", "start-equals-end"],
)
def test_unstorable_text_and_open_time_windows_are_rejected(
    client: TestClient,
    family_db: sessionmaker[Session],
    sent_emails: list[tuple[str, str, str]],
    mutate: Any,
) -> None:
    body = copy.deepcopy(next(row for row in REQUEST_FIXTURES if row["care_type"] == "day"))
    mutate(body)

    assert client.post("/family/requests", json=body).status_code == 422
    assert sent_emails == []


@pytest.mark.db
def test_magic_link_email_is_sent_after_the_response(
    family_db: sessionmaker[Session],
    sent_emails: list[tuple[str, str, str]],
) -> None:
    form = CareRequestIn.model_validate(payload())
    with family_db() as session:
        service.create_family_request(session, form, client_ip=None)
        background = BackgroundTasks()
        family_router.resend_magic_link(
            MagicLinkIn(email=form.requester.email), background, session
        )

    assert sent_emails == []  # nothing that takes time before the 202
    assert len(background.tasks) == 1


@pytest.mark.db
@pytest.mark.parametrize(
    ("section", "field", "value"),
    [
        ("requester", "first_name", "   "),
        ("requester", "last_name", "\t "),
        ("care_recipient", "first_name", "\u00a0 "),
        ("schedule", "weekdays", [1, 1, 1]),
    ],
)
def test_family_form_reports_invalid_field(client, family_db, sent_emails, section, field, value):
    body = payload()
    body[section][field] = value
    response = client.post("/family/requests", json=body)
    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert error["loc"] == ["body", section, field]
    assert "input" not in error
    assert sent_emails == []


@pytest.mark.db
def test_start_must_be_today_or_later_in_rome(client, family_db, sent_emails):
    body = payload()
    body["period"]["start"] = "2027-01-14"
    response = client.post("/family/requests", json=body)
    assert response.status_code == 422
    assert "period.start" in response.json()["detail"]
    assert sent_emails == []
    with family_db() as session:
        assert session.scalar(select(CareRequest.id)) is None

    body["period"]["start"] = "2027-01-15"
    submit(client, body)
    assert len(sent_emails) == 1


def test_missing_field_does_not_echo_family_data(client, caplog):
    body = payload()
    del body["schedule"]
    response = client.post("/family/requests", json=body)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "schedule"]
    for value in (body["requester"]["email"], body["free_text"]):
        assert value not in response.text
        assert value not in caplog.text


def test_address_is_stored_with_the_request(client, family_db, sent_emails) -> None:
    body = payload()
    address = {
        "street": " Via Emilia Est ",
        "house_number": "",
        "postal_code": "41121",
        "lat": 44.6405,
        "lon": 10.9405,
    }
    body["care_recipient"] |= {"municipality_code": "036023", "address": address}
    submit(client, body)
    with family_db() as session:
        stored = session.scalars(select(CareRecipient)).one()
        assert (stored.street, stored.house_number) == ("Via Emilia Est", None)
        assert (stored.postal_code, stored.lat, stored.lon) == ("41121", 44.6405, 10.9405)


@pytest.mark.parametrize(
    "change",
    [{"lat": 41.9, "lon": 12.5}, {"street": " "}, {"lat": 0}, {"postal_code": "ABC"}],
    ids=["other-town", "blank-street", "abroad", "bad-cap"],
)
def test_wrong_address_is_rejected_without_echo(client, family_db, sent_emails, change) -> None:
    body = payload()
    address = {"street": "Via Segretissima", "lat": 44.6405, "lon": 10.9405} | change
    body["care_recipient"] |= {"municipality_code": "036023", "address": address}
    response = client.post("/family/requests", json=body)
    assert response.status_code == 422
    assert "Segretissima" not in response.text
    assert sent_emails == []

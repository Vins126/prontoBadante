# ruff: noqa: F401, F811 - the fixtures imported below are also arguments
"""Leaving only a first name and a phone to be called back (#59)."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.families.callbacks import RETENTION, canonical_phone, forget_phone
from app.main import app
from app.models import AuditLog, CallbackRequest, User
from app.models.enums import Role
from app.routers.family import rate_limiter
from app.security import current_user
from tests.test_requests_queue import engine, session

pytestmark = pytest.mark.db

ROSA = {"first_name": "Rosa", "phone": "000 1234567"}


@pytest.fixture
def client(session: Session):
    rate_limiter.clear()
    yield TestClient(app)
    rate_limiter.clear()
    app.dependency_overrides.pop(current_user, None)


def _sign_in(session: Session, role: Role) -> User:
    user = session.scalars(select(User).where(User.role == role)).first()
    assert user is not None
    app.dependency_overrides[current_user] = lambda: user
    return user


def _audit(session: Session, action: str) -> list[AuditLog]:
    return list(session.scalars(select(AuditLog).where(AuditLog.action == action)))


def test_leave_a_phone_then_the_operator_calls_and_it_is_deleted(client, session) -> None:
    assert client.post("/family/callbacks", json=ROSA).status_code == 204
    operator = _sign_in(session, Role.OPERATOR)
    response = client.get("/callbacks")
    assert response.headers["cache-control"] == "no-store"
    [item] = response.json()
    assert (item["first_name"], item["phone"]) == ("Rosa", "+390001234567")
    assert set(item) == {"id", "first_name", "phone", "created_at"}

    assert client.delete(f"/callbacks/{item['id']}").status_code == 204
    assert client.delete(f"/callbacks/{item['id']}").status_code == 404
    assert client.get("/callbacks").json() == []
    assert session.scalars(select(CallbackRequest)).all() == []
    # Who did what stays, without the name or the phone.
    actions = ("callback.requested", "callback.listed", "callback.done")
    rows = [row for action in actions for row in _audit(session, action)]
    assert [row.actor_user_id for row in rows] == [None, operator.id, operator.id]
    assert "Rosa" not in str([row.details for row in rows])
    assert "1234567" not in str([row.details for row in rows])


@pytest.mark.parametrize(
    "phone", ["000 1234567", "+39 000 1234567", "0039 000 1234567", "0001234567"]
)
def test_the_same_phone_waits_once(client, session, phone) -> None:
    client.post("/family/callbacks", json=ROSA)
    assert client.post("/family/callbacks", json=ROSA | {"phone": phone}).status_code == 204
    assert len(session.scalars(select(CallbackRequest)).all()) == 1
    assert len(_audit(session, "callback.requested")) == 1


@pytest.mark.parametrize(
    "body",
    [
        {"first_name": "Rosa"},
        ROSA | {"phone": "chiamami"},
        ROSA | {"phone": "        "},
        ROSA | {"phone": "12345"},
        ROSA | {"first_name": "   "},
        ROSA | {"first_name": "R" * 81},
    ],
)
def test_invalid_input_is_refused_and_never_echoed(client, session, body) -> None:
    response = client.post("/family/callbacks", json=body)
    assert response.status_code == 422
    assert "chiamami" not in response.text and "Rosa" not in response.text
    assert session.scalars(select(CallbackRequest)).all() == []


def test_nobody_waits_more_than_thirty_days(client, session) -> None:
    now = datetime.now(UTC)
    for phone, age in (("+391", RETENTION + timedelta(minutes=1)), ("+392", timedelta(days=29))):
        session.add(CallbackRequest(first_name="Rosa", phone=phone, created_at=now - age))
    session.commit()
    _sign_in(session, Role.OPERATOR)
    assert [item["phone"] for item in client.get("/callbacks").json()] == ["+392"]
    session.expire_all()
    assert [row.phone for row in session.scalars(select(CallbackRequest))] == ["+392"]


def test_the_oldest_comes_first(client, session) -> None:
    now = datetime.now(UTC)
    for phone, hours in (("+391", 1), ("+392", 5), ("+393", 3)):
        created = now - timedelta(hours=hours)
        session.add(CallbackRequest(first_name="Rosa", phone=phone, created_at=created))
    session.commit()
    _sign_in(session, Role.ADMIN)
    assert [i["phone"] for i in client.get("/callbacks").json()] == ["+392", "+393", "+391"]


def test_the_full_form_replaces_the_callback(client, session) -> None:
    client.post("/family/callbacks", json=ROSA)
    client.post("/family/callbacks", json=ROSA | {"phone": "000 7654321"})
    forget_phone(session, None)
    forget_phone(session, "+39 000 1234567")
    session.commit()
    left = session.scalars(select(CallbackRequest.phone)).all()
    assert left == [canonical_phone("000 7654321")]


def test_only_staff_see_the_list(client, session) -> None:
    url = f"/callbacks/{uuid.uuid4()}"
    assert (client.get("/callbacks").status_code, client.delete(url).status_code) == (401, 401)
    _sign_in(session, Role.CAREGIVER)
    assert (client.get("/callbacks").status_code, client.delete(url).status_code) == (403, 403)


def test_callbacks_have_their_own_rate_limit(client, session) -> None:
    for number in range(rate_limiter.limit):
        body = ROSA | {"phone": f"000 12345{number:02}"}
        assert client.post("/family/callbacks", json=body).status_code == 204
    refused = client.post("/family/callbacks", json=ROSA)
    assert refused.status_code == 429 and refused.headers["retry-after"]
    # The full form has its own count: it answers about its content, not about the limit.
    assert client.post("/family/requests", json={}).status_code == 422

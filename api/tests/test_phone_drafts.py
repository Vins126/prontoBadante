"""A call leaves a draft; only an operator makes it a request (#112)."""

from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import make_transient

from app.families import callbacks
from app.families.service import create_family_request
from app.main import app
from app.models import AuditLog, CallbackRequest, CareRequest, PhoneDraft, User
from app.models.enums import RequestStatus, Role
from app.personal_data.export import export_request
from app.phone import drafts
from app.phone.questionnaire import Call, Outcome
from app.schemas.requests import CareRequestIn
from app.security import current_user
from tests.test_phone_call import ANNA, CARE_ANSWERS
from tests.test_requests_queue import engine, session  # noqa: F401

pytestmark = pytest.mark.db


@pytest.fixture
def client(session):  # noqa: F811
    yield TestClient(app)
    app.dependency_overrides.pop(current_user, None)


def _sign_in(session, role: Role) -> User:  # noqa: F811
    user = session.scalars(select(User).where(User.role == role)).first()
    assert user is not None
    app.dependency_overrides[current_user] = lambda: user
    return user


def _leave(session, *said: str) -> Outcome:  # noqa: F811
    call = Call(today=datetime.now(UTC).date(), person_available=False)
    call.start()
    for text in said:
        call.hear(text)
    return drafts.keep(session, call)


def _count(session, table) -> int:  # noqa: F811
    return session.scalar(select(func.count()).select_from(table))


FORM = {
    "requester": {
        "first_name": "Anna",
        "last_name": "Prova",
        "email": "anna.prova@example.org",
        "phone": "0001234567",
        "relationship_to_recipient": "child",
    },
    "care_recipient": {
        "first_name": "Maria",
        "birth_year": 1942,
        "municipality_code": "037006",
        "functional_needs": ["personal_hygiene", "cooking"],
        "languages": ["it"],
    },
    "care_type": "hourly",
    "schedule": {"weekdays": [1, 2, 3], "start_time": "09:00", "end_time": "13:00"},
    "period": {"start": str(date.today() + timedelta(days=7))},
    "consent_health_data": True,
}


def test_the_operator_reads_completes_and_the_draft_goes(client, session) -> None:  # noqa: F811
    before = _count(session, CareRequest)
    assert _leave(session, *ANNA, "sì", *CARE_ANSWERS) is Outcome.DRAFT
    assert _count(session, CareRequest) == before  # nothing starts by itself

    operator = _sign_in(session, Role.OPERATOR)
    listed = client.get("/phone-drafts")
    assert listed.headers["cache-control"] == "no-store"
    [item] = listed.json()
    assert set(item) == {"id", "first_name", "phone", "created_at"}  # no answers in the list
    path = f"/phone-drafts/{item['id']}"
    draft = client.get(path).json()
    assert draft["municipality_name"] == "Bologna"
    assert draft["answers"]["functional_needs"] == ["personal_hygiene", "cooking"]
    assert draft["answers"]["weekdays"] == [1, 2, 3, 4, 5]

    refused = client.post(f"{path}/request", json=FORM | {"consent_health_data": False})
    assert refused.status_code == 422
    assert client.get(path).status_code == 200  # still there

    created = client.post(f"{path}/request", json=FORM)
    assert created.status_code == 201, created.text
    assert client.get(path).status_code == 404
    assert client.post(f"{path}/request", json=FORM).status_code == 404
    request = session.get(CareRequest, created.json()["id"])
    assert request is not None
    assert request.status is RequestStatus.SUBMITTED
    assert _count(session, CareRequest) == before + 1
    rows = session.scalars(select(AuditLog).where(AuditLog.entity_id == item["id"])).all()
    assert [(row.action, row.actor_user_id) for row in rows] == [
        ("phone_draft.left", None),
        ("phone_draft.viewed", operator.id),
        ("phone_draft.viewed", operator.id),
        ("phone_draft.completed", operator.id),
    ]


def test_a_draft_thrown_away_leaves_nothing(client, session) -> None:  # noqa: F811
    _leave(session, *ANNA, "sì", *CARE_ANSWERS)
    _sign_in(session, Role.OPERATOR)
    [item] = client.get("/phone-drafts").json()
    assert client.delete(f"/phone-drafts/{item['id']}").status_code == 204
    assert client.delete(f"/phone-drafts/{item['id']}").status_code == 404
    assert _count(session, PhoneDraft) == 0


def test_only_the_staff_reads_drafts(client, session) -> None:  # noqa: F811
    _leave(session, *ANNA, "sì", *CARE_ANSWERS)
    draft_id = session.scalar(select(PhoneDraft.id))
    for path in ("/phone-drafts", f"/phone-drafts/{draft_id}"):
        assert client.get(path).status_code == 401
    app.dependency_overrides[current_user] = lambda: User(
        email="c@example.org", full_name="C", role=Role.CAREGIVER, is_active=True
    )
    assert client.get("/phone-drafts").status_code == 403


def test_without_consent_only_name_and_phone(session) -> None:  # noqa: F811
    assert _leave(session, *ANNA, "no") is Outcome.CALLBACK
    [callback] = session.scalars(select(CallbackRequest)).all()
    assert (callback.first_name, callback.phone) == ("Anna", "+390001234567")
    assert _count(session, PhoneDraft) == 0
    assert _leave(session, "operatore", "no", "no") is Outcome.NOTHING


def test_calling_again_replaces_the_draft_and_the_call_back(session) -> None:  # noqa: F811
    _leave(session, *ANNA, "no")
    _leave(session, *ANNA, "sì", "per mia madre", "sì")
    _leave(session, *ANNA, "sì", "per mio marito", "sì")
    [draft] = session.scalars(select(PhoneDraft)).all()
    assert draft.answers["relationship_to_recipient"] == "spouse"
    assert _count(session, CallbackRequest) == 0


def test_expired_or_replaced_by_the_web_form(session) -> None:  # noqa: F811
    _leave(session, *ANNA, "sì", *CARE_ANSWERS)
    draft = session.scalar(select(PhoneDraft))
    draft.created_at = datetime.now(UTC) - callbacks.RETENTION - timedelta(minutes=1)
    session.commit()
    assert drafts.forget_expired(session) == 1

    _leave(session, *ANNA, "sì", *CARE_ANSWERS)
    callbacks.forget_phone(session, "000 1234567")
    assert _count(session, PhoneDraft) == 0


def test_the_draft_is_in_the_copy_of_the_family(client, session) -> None:  # noqa: F811
    _leave(session, *ANNA, "sì", *CARE_ANSWERS)
    [draft] = drafts.drafts_of(session, "000 1234567")
    session.expunge(draft)
    request = create_family_request(session, CareRequestIn.model_validate(FORM), client_ip=None)
    make_transient(draft)  # they called again after sending the form
    session.add(draft)
    session.commit()
    copy = export_request(session, request.id)
    assert copy is not None
    assert copy.data["phone_drafts"][0]["answers"]["birth_year"] == 1942
    assert "TELEFONATA CON L'ASSISTENTE AUTOMATICO" in copy.summary
    assert "nata nel 1942" in copy.summary

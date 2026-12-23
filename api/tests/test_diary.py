# ruff: noqa: F401, F811 - the fixtures imported below are also arguments
"""The diary of a request, the notes of the operators and who follows it (#107)."""

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.main import app
from app.matching import outcome
from app.models import AuditLog, Caregiver, CareRequest, Match, RequestNote, User
from app.models.enums import RequestStatus, Role
from app.personal_data.export import export_request
from app.retention import erase_caregiver, erase_request
from app.security import current_user
from tests.test_match_decision import (
    _ranked,
    _says_yes,
    client,
    operator,
    proposed,
    seeded,
    session,
)

pytestmark = pytest.mark.db

NOTE = "zznota richiamare la figlia"


@pytest.fixture
def colleague(session: Session) -> User:
    return _user(session, "Paolo Collega")


def _user(session: Session, name: str, role: Role = Role.OPERATOR, active: bool = True) -> User:
    user = User(
        email=f"c-{uuid.uuid4().hex[:8]}@example.org",
        full_name=name,
        role=role,
        password_hash="x",
        totp_enabled=True,
        is_active=active,
    )
    session.add(user)
    session.commit()
    return user


def _as(user: User) -> None:
    app.dependency_overrides[current_user] = lambda: user


def _notes(session: Session, match: Match) -> list[str]:
    found = select(RequestNote.text).where(RequestNote.request_id == match.request_id)
    return list(session.scalars(found))


def _diary(client: TestClient, request_id: uuid.UUID) -> dict:  # type: ignore[type-arg]
    r = client.get(f"/requests/{request_id}/diary")
    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "no-store"
    return r.json()


def test_the_story_of_a_request(
    client: TestClient, session: Session, proposed: Match, operator: User
) -> None:
    url = f"/matches/{proposed.id}"
    candidate = _ranked(proposed)[0]
    chosen = session.get_one(Caregiver, candidate.caregiver_id)
    r = client.post(f"{url}/decision", json={"candidate_id": str(candidate.id)})
    assert r.status_code == 200, r.text
    _says_yes(client, url)
    assert client.post(f"{url}/send", json={"channel": "phone"}).status_code == 200
    r = client.post(f"/requests/{proposed.request_id}/notes", json={"text": f"  {NOTE} "})
    assert r.status_code == 204, r.text
    assert client.post(f"{url}/outcome", json={"outcome": "accepted"}).status_code == 200

    entries = _diary(client, proposed.request_id)["entries"]
    name = f"{chosen.first_name} {chosen.last_name}"
    assert [(e["action"], e["value"], e["person"], e["text"]) for e in entries][-5:] == [
        ("match.decided", None, name, None),
        ("match.caregiver_answered", "yes", name, None),
        ("match.sent", "phone", name, None),
        ("request.note_added", None, None, NOTE),
        ("match.outcome_recorded", "accepted", name, None),
    ]
    assert {e["actor_name"] for e in entries[-5:]} == {"Operatrice Prova"}

    # Reading it is in the access log, and does not show up in the diary itself.
    logged = session.scalars(
        select(AuditLog).where(AuditLog.entity_id == str(proposed.request_id))
    ).all()
    assert "request.diary_viewed" in {row.action for row in logged}
    assert NOTE not in str([row.details for row in logged])
    assert not {"request.viewed", "request.diary_viewed"} & {e["action"] for e in entries}


def test_reassigning_is_audited_and_changes_the_list(
    client: TestClient, session: Session, proposed: Match, operator: User, colleague: User
) -> None:
    url = f"/requests/{proposed.request_id}"
    for user in (operator, colleague):
        r = client.put(f"{url}/operator", json={"operator_id": str(user.id)})
        assert r.status_code == 204, r.text
    # Giving it again to the same person is not an event.
    assert client.put(f"{url}/operator", json={"operator_id": str(colleague.id)}).is_success

    diary = _diary(client, proposed.request_id)
    assert diary["assigned_operator_id"] == str(colleague.id)
    events = [e for e in diary["entries"] if e["action"] == "request.assigned"]
    assert [e["person"] for e in events] == ["Operatrice Prova", "Paolo Collega"]
    row = session.scalars(
        select(AuditLog).where(AuditLog.action == "request.assigned").order_by(AuditLog.id.desc())
    ).first()
    assert row is not None and row.details == {
        "assigned_from": str(operator.id),
        "assigned_to": str(colleague.id),
    }

    def mine() -> tuple[list[str], int]:
        body = client.get("/requests", params={"mine": True}).json()
        return [i["id"] for i in body["items"]], sum(body["counts"].values())

    assert mine() == ([], 0)
    _as(colleague)
    assert mine() == ([str(proposed.request_id)], 1)


def test_only_active_staff_can_follow_a_request(
    client: TestClient, session: Session, proposed: Match, operator: User
) -> None:
    before = session.get_one(CareRequest, proposed.request_id).assigned_operator_id
    gone = _user(session, "Non Attivo", active=False)
    caregiver = _user(session, "Una Badante", role=Role.CAREGIVER)
    offered = {o["id"] for o in _diary(client, proposed.request_id)["operators"]}
    assert str(operator.id) in offered
    for wrong in (gone.id, caregiver.id, uuid.uuid4()):
        assert str(wrong) not in offered
        r = client.put(
            f"/requests/{proposed.request_id}/operator", json={"operator_id": str(wrong)}
        )
        assert r.status_code == 409
    session.expire_all()
    assert session.get_one(CareRequest, proposed.request_id).assigned_operator_id == before


def test_who_can_delete_a_note(
    client: TestClient, session: Session, proposed: Match, operator: User, colleague: User
) -> None:
    url = f"/requests/{proposed.request_id}/notes"
    for body in ({"text": "  "}, {"text": ""}, {"text": "x" * 2001}):
        r = client.post(url, json=body)
        assert r.status_code == 422
        assert "xxx" not in r.text
    for _ in range(2):
        assert client.post(url, json={"text": NOTE}).status_code == 204
    first, second = session.scalars(
        select(RequestNote.id).where(RequestNote.request_id == proposed.request_id)
    ).all()

    _as(colleague)
    assert client.delete(f"{url}/{first}").status_code == 403
    _as(operator)
    assert client.delete(f"/requests/{uuid.uuid4()}/notes/{first}").status_code == 404
    assert client.delete(f"{url}/{first}").status_code == 204
    assert client.delete(f"{url}/{first}").status_code == 404
    _as(_user(session, "Ada Admin", role=Role.ADMIN))
    assert client.delete(f"{url}/{second}").status_code == 204
    assert _notes(session, proposed) == []


@pytest.mark.parametrize("role", [None, Role.CAREGIVER])
def test_only_for_staff(
    client: TestClient, session: Session, proposed: Match, role: Role | None
) -> None:
    app.dependency_overrides.clear()
    if role:
        _as(_user(session, "Badante", role=role))
    url, status = f"/requests/{proposed.request_id}", 403 if role else 401
    assert client.get(f"{url}/diary").status_code == status
    assert client.post(f"{url}/notes", json={"text": NOTE}).status_code == status
    assert client.delete(f"{url}/notes/{uuid.uuid4()}").status_code == status
    body = {"operator_id": str(uuid.uuid4())}
    assert client.put(f"{url}/operator", json=body).status_code == status


def test_unknown_request(client: TestClient, operator: User) -> None:
    url = f"/requests/{uuid.uuid4()}"
    assert client.get(f"{url}/diary").status_code == 404
    assert client.post(f"{url}/notes", json={"text": NOTE}).status_code == 404
    body = {"operator_id": str(operator.id)}
    assert client.put(f"{url}/operator", json=body).status_code == 404


def test_notes_follow_the_copy_and_the_erasure(
    client: TestClient, session: Session, proposed: Match, operator: User
) -> None:
    caregiver = session.get_one(Caregiver, _ranked(proposed)[0].caregiver_id)
    url = f"/requests/{proposed.request_id}/notes"
    for written in (NOTE, f"Sentita {caregiver.first_name}, ci pensa"):
        assert client.post(url, json={"text": written}).status_code == 204

    copy = export_request(session, proposed.request_id)
    assert copy is not None
    assert copy.data["request_notes"][0]["text"] == NOTE
    assert "Nota interna: zznota" in copy.summary
    assert "Note interne: Nota interna" in copy.texts_to_read

    # A caregiver who leaves takes away the notes that name her, not the others.
    erase_caregiver(session, caregiver.id)
    session.commit()
    assert _notes(session, proposed) == [NOTE]

    request_id = proposed.request_id
    session.get_one(CareRequest, proposed.request_id).status = RequestStatus.CLOSED
    session.commit()
    assert erase_request(session, request_id)
    session.commit()
    assert not session.scalars(
        select(RequestNote).where(RequestNote.request_id == request_id)
    ).all()


def test_no_prompt_or_email_reads_the_notes() -> None:
    """Only these files know the notes. A new one has to be thought about."""
    from pathlib import Path

    root = Path(outcome.__file__).parents[1]
    readers = {
        str(path.relative_to(root))
        for path in root.rglob("*.py")
        if "RequestNote" in path.read_text() or "request_notes" in path.read_text()
    }
    assert readers == {
        "models/__init__.py",
        "models/requests.py",
        "families/diary.py",
        "personal_data/export.py",
        "personal_data/fields.py",
        "retention.py",
        "synthetic/load.py",
    }

# ruff: noqa: F401, F811 - the fixtures imported below are also arguments
"""A caregiver keeps her own profile up to date, an operator her contacts (#88)."""

import uuid
from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.main import app
from app.matching.criteria import HardFilter
from app.matching.filters import CaregiverFacts, RequestFacts, apply_hard_filters
from app.models import AuditLog, Caregiver, Municipality, Qualification, User
from app.models.enums import (
    AvailabilityType,
    CaregiverStatus,
    QualificationType,
    Role,
)
from tests.test_caregiver_application import (
    APPLICATIONS,
    authenticate_as,
    clear_application_limiter,
    clear_dependency_overrides,
    engine,
    payload,
    session,
)

pytestmark = pytest.mark.db

SECRET_PHONE = "+39 000 7654321"


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def me(client: TestClient, session: Session) -> Caregiver:
    """A new caregiver, signed in; still a candidate."""
    body = payload(0)
    assert client.post("/caregivers/applications", json=body).status_code == 201
    authenticate_as(session, body["email"].lower())
    caregiver = session.scalar(select(Caregiver))
    assert caregiver is not None
    return caregiver


def _staff(session: Session) -> User:
    if session.scalar(select(User).where(User.email == "op@example.org")) is None:
        session.add(
            User(
                id=uuid.uuid4(),
                email="op@example.org",
                full_name="Op",
                role=Role.OPERATOR,
                password_hash="x",
                totp_enabled=True,
            )
        )
        session.commit()
    return authenticate_as(session, "op@example.org")


def _profile(client: TestClient, **changes: object) -> dict[str, object]:
    current = client.get("/caregivers/me").json()
    names = (
        *("phone", "municipality_code", "address", "max_distance_km", "has_driving_license"),
        *("has_car", "ok_with_pets", "smoker", "cooking_styles", "diets_handled", "bio"),
        *("languages", "skills"),
    )
    return {name: current[name] for name in names} | changes


def _set_status(session: Session, caregiver: Caregiver, status: CaregiverStatus) -> None:
    session.expire_all()
    session.get_one(Caregiver, caregiver.id).status = status
    session.commit()


def _audit(session: Session, action: str) -> list[AuditLog]:
    session.expire_all()
    return list(session.scalars(select(AuditLog).where(AuditLog.action == action)))


def test_the_caregiver_changes_her_profile(client, session, me) -> None:
    body = _profile(
        client,
        phone=SECRET_PHONE,
        max_distance_km=77,
        bio="Mi piace cucinare",
        languages=[{"language": "it", "level": "native"}, {"language": "fr", "level": "basic"}],
        skills=[{"skill": "nutrition", "years_experience": 9}],
    )
    r = client.put("/caregivers/me", json=body)
    assert r.status_code == 200, r.text
    saved = client.get("/caregivers/me").json()
    assert {name: saved[name] for name in body} == body | {
        "languages": sorted(body["languages"], key=lambda item: item["language"])
    }
    [row] = _audit(session, "caregiver.updated")
    assert "phone" in row.details["fields"] and "skills" in row.details["fields"]
    assert SECRET_PHONE not in str(row.details) and "cucinare" not in str(row.details)

    # Saving the same thing again changes nothing and writes nothing.
    assert client.put("/caregivers/me", json=_profile(client)).status_code == 200
    assert len(_audit(session, "caregiver.updated")) == 1


def test_address_can_be_added_and_removed(client, session, me) -> None:
    town = session.get(Municipality, me.municipality_code)
    address = {
        "street": "Via Prova",
        "house_number": "1",
        "postal_code": None,
        "lat": town.lat,
        "lon": town.lon,
    }
    r = client.put("/caregivers/me", json=_profile(client, address=address))
    assert r.json()["address"] == address
    r = client.put("/caregivers/me", json=_profile(client, address=address | {"lat": 36.0}))
    assert r.status_code == 422
    assert client.put("/caregivers/me", json=_profile(client, address=None)).status_code == 200
    session.expire_all()
    stored = session.get(Caregiver, me.id)
    assert (stored.street, stored.house_number, stored.lat, stored.lon) == (None,) * 4


def test_invalid_changes_are_refused(client, session, me) -> None:
    twice = [{"language": "it", "level": "basic"}] * 2
    for changes in (
        {"languages": []},
        {"languages": twice},
        {"skills": [{"skill": "mobility", "years_experience": 1}] * 2},
        {"municipality_code": "999999"},
        {"max_distance_km": 301},
        {"phone": "chiamami"},
        {"status": "active"},
        {"email": "altra@example.org"},
    ):
        before = client.get("/caregivers/me").json()
        r = client.put("/caregivers/me", json=_profile(client, **changes))
        if set(changes) <= {"status", "email"}:
            # Not hers to change: refused or ignored, never applied.
            assert client.get("/caregivers/me").json() == before
        else:
            assert r.status_code == 422, changes
            assert "chiamami" not in r.text
    assert _audit(session, "caregiver.updated") == []


def test_skill_changes_are_flagged_only_after_the_approval(client, session, me) -> None:
    more = [{"skill": "mobility", "years_experience": 3}]
    assert client.put("/caregivers/me", json=_profile(client, skills=more)).status_code == 200
    assert client.get("/caregivers/me").json()["skills_changed_at"] is None

    _set_status(session, me, CaregiverStatus.ACTIVE)
    client.put("/caregivers/me", json=_profile(client, max_distance_km=5))
    assert client.get("/caregivers/me").json()["skills_changed_at"] is None
    more = [{"skill": "mobility", "years_experience": 30}]
    client.put("/caregivers/me", json=_profile(client, skills=more))

    staff = _staff(session)
    [listed] = client.get("/caregivers").json()["items"]
    assert listed["skills_changed_at"]
    for _ in range(2):
        r = client.post(f"/caregivers/{me.id}/skills-check")
        assert r.status_code == 200 and r.json()["skills_changed_at"] is None
    [row] = _audit(session, "caregiver.skills_checked")
    assert row.actor_user_id == staff.id


def test_new_qualifications_are_unverified_and_the_last_valid_one_stays(
    client, session, me
) -> None:
    new = {
        "type": "oss",
        "title": None,
        "issuer": "Ente Prova",
        "issued_on": "2024-01-15",
        "expires_on": None,
    }
    r = client.post("/caregivers/me/qualifications", json=new | {"verified_at": "2026-01-01"})
    assert r.status_code == 422 or r.json()["verified_at"] is None
    session.expire_all()
    for q in session.scalars(select(Qualification)):
        session.delete(q)
    session.commit()
    ids = [client.post("/caregivers/me/qualifications", json=new).json()["id"] for _ in range(2)]
    first = session.get(Qualification, uuid.UUID(ids[0]))
    assert first.verified_at is None

    staff = _staff(session)
    assert client.post(f"/caregivers/{me.id}/qualifications/{ids[0]}/verify").status_code == 200
    _set_status(session, me, CaregiverStatus.ACTIVE)
    authenticate_as(session, session.get(Caregiver, me.id).email)
    assert client.delete(f"/caregivers/me/qualifications/{ids[0]}").status_code == 409
    assert client.delete(f"/caregivers/me/qualifications/{uuid.uuid4()}").status_code == 404

    # Replaced: the new one is verified, then the old one goes.
    authenticate_as(session, staff.email)
    client.post(f"/caregivers/{me.id}/qualifications/{ids[1]}/verify")
    authenticate_as(session, session.get(Caregiver, me.id).email)
    assert client.delete(f"/caregivers/me/qualifications/{ids[0]}").status_code == 204
    left = client.get("/caregivers/me").json()["qualifications"]
    assert [q["id"] for q in left] == [ids[1]]
    [row] = _audit(session, "qualification.removed")
    assert row.details == {"caregiver_id": str(me.id), "was_verified": True}


def test_a_caregiver_touches_only_her_own_profile(client, session, me) -> None:
    other = payload(1)
    assert client.post("/caregivers/applications", json=other).status_code == 201
    session.expire_all()
    stranger = session.scalar(select(Caregiver).where(Caregiver.id != me.id))
    foreign = Qualification(
        id=uuid.uuid4(),
        caregiver_id=stranger.id,
        type=QualificationType.OSS,
        issuer="Ente",
        issued_on=date(2024, 1, 1),
    )
    session.add(foreign)
    session.commit()
    assert client.delete(f"/caregivers/me/qualifications/{foreign.id}").status_code == 404
    for method, path in (
        ("GET", f"/caregivers/{me.id}"),
        ("GET", "/caregivers"),
        ("PUT", f"/caregivers/{stranger.id}/contacts"),
        ("PUT", f"/caregivers/{me.id}/contacts"),
        ("POST", f"/caregivers/{me.id}/skills-check"),
    ):
        body = {} if method == "PUT" else None
        assert client.request(method, path, json=body).status_code == 403, path
    # And staff have no profile of their own to change.
    _staff(session)
    assert client.get("/caregivers/me").status_code == 403


def test_the_internal_note_is_not_shown_to_the_caregiver(client, session, me) -> None:
    session.get(Caregiver, me.id).review_note = "Colloquio da ripetere"
    session.commit()
    assert "Colloquio" not in client.get("/caregivers/me").text
    assert "Colloquio" not in client.put("/caregivers/me", json=_profile(client)).text
    _staff(session)
    assert "Colloquio" in client.get(f"/caregivers/{me.id}").text


def test_the_operator_changes_contacts_and_distance(client, session, me) -> None:
    second = payload(1)
    client.post("/caregivers/applications", json=second)
    staff = _staff(session)
    url = f"/caregivers/{me.id}/contacts"
    body = {
        "email": "Nuova@Example.org",
        "phone": SECRET_PHONE,
        "municipality_code": me.municipality_code,
        "address": None,
        "max_distance_km": 42,
    }
    assert client.put(url, json=body | {"email": second["email"].upper()}).status_code == 409
    r = client.put(url, json=body)
    assert r.status_code == 200, r.text
    assert (r.json()["email"], r.json()["max_distance_km"]) == ("nuova@example.org", 42)
    session.expire_all()
    # The email is the login too.
    assert session.get(User, session.get(Caregiver, me.id).user_id).email == "nuova@example.org"
    [row] = _audit(session, "caregiver.updated")
    assert row.actor_user_id == staff.id
    assert set(row.details["fields"]) >= {"email", "phone", "max_distance_km"}
    assert "nuova" not in str(row.details) and SECRET_PHONE not in str(row.details)
    assert client.put(f"/caregivers/{uuid.uuid4()}/contacts", json=body).status_code == 404


def test_a_new_distance_counts_in_the_next_match(client, session, me) -> None:
    far = next(
        town
        for town in session.scalars(select(Municipality))
        if town.istat_code != me.municipality_code
    )
    home = session.get(Municipality, me.municipality_code)

    def too_far() -> bool:
        session.expire_all()
        caregiver = session.get(Caregiver, me.id)
        facts = CaregiverFacts.from_model(caregiver, home.lat, home.lon)
        slot = facts.availabilities[0]
        request = RequestFacts(
            lat=far.lat,
            lon=far.lon,
            care_type=slot.type,
            weekdays=slot.weekdays,
            start_date=slot.available_from,
            start_time=slot.start_time,
            end_time=slot.end_time,
            smoking_ok=True,
        )
        failed = [name for e in apply_hard_filters(request, [facts]).excluded for name in e.failed]
        return HardFilter.WITHIN_DISTANCE in failed

    client.put("/caregivers/me", json=_profile(client, max_distance_km=0))
    assert too_far() is True
    client.put("/caregivers/me", json=_profile(client, max_distance_km=300))
    assert too_far() is False


def test_changing_the_availability_is_audited(client, session, me) -> None:
    slot = client.get("/caregivers/me").json()["availabilities"][0] | {"min_weeks": 2}
    slot.pop("id")
    assert client.put("/caregivers/me/availabilities", json=[slot]).status_code == 200
    [row] = _audit(session, "caregiver.updated")
    assert row.details == {"fields": ["availabilities"]}

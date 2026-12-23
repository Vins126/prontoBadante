"""Search with no result: closest caregivers, contact with the family, edit and new search."""

import uuid
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.db import get_engine
from app.families import follow_up
from app.mail import MailError
from app.main import app
from app.matching.alternatives import closest, differences
from app.matching.criteria import HardFilter
from app.matching.filters import (
    CaregiverFacts,
    Excluded,
    RequestFacts,
    Slot,
    apply_hard_filters,
)
from app.models import (
    AuditLog,
    Availability,
    Caregiver,
    CareRequest,
    Job,
    LlmCall,
    Match,
    MatchCandidate,
    Municipality,
    User,
)
from app.models.enums import (
    AvailabilityType,
    CaregiverStatus,
    FunctionalNeed,
    Gender,
    RequestStatus,
    Role,
    Skill,
)
from app.security import current_user
from app.synthetic.generate import _municipalities, generate
from app.synthetic.load import load_all
from tests.test_matching_pipeline import API_ROOT, FakeLlm, _request_with, _run

REQUEST_TERMS = (
    "care_type",
    "weekdays",
    "start_time",
    "end_time",
    "start_date",
    "end_date",
    "private_room_available",
    "needs_driver",
)
WEEK = frozenset({1, 2, 3, 4, 5})
REQ = RequestFacts(
    lat=44.65,
    lon=10.92,
    care_type=AvailabilityType.DAY,
    weekdays=WEEK,
    start_date=date(2027, 1, 11),
    start_time=time(8),
    end_time=time(20),
)
SLOT = Slot(
    type=AvailabilityType.DAY,
    weekdays=WEEK,
    available_from=date(2027, 1, 1),
    start_time=time(8),
    end_time=time(20),
)


def _cg(n: int = 1, **changes: object) -> CaregiverFacts:
    base = CaregiverFacts(
        id=uuid.UUID(int=n),
        status=CaregiverStatus.ACTIVE,
        lat=44.65,
        lon=10.92,
        max_distance_km=20,
        gender=Gender.FEMALE,
        availabilities=(SLOT,),
    )
    return replace(base, **changes)  # type: ignore[arg-type]


def _excluded(req: RequestFacts, cg: CaregiverFacts) -> Excluded:
    [item] = apply_hard_filters(req, [cg]).excluded
    return item


@pytest.mark.parametrize(
    ("req", "changes", "expected"),
    [
        (
            {},
            {"availabilities": (replace(SLOT, end_time=time(14)),)},
            ("schedule_overlap", "Lun-Ven, 08:00-20:00", "Lun-Ven, 08:00-14:00"),
        ),
        (
            {},
            {"availabilities": (replace(SLOT, type=AvailabilityType.LIVE_IN),)},
            ("care_type", "Assistenza diurna", "Convivenza"),
        ),
        (
            {},
            {"availabilities": (replace(SLOT, available_from=date(2027, 2, 1), max_weeks=8),)},
            ("period", "dal 11/01/2027 senza una fine", "dal 01/02/2027, massimo 8 settimane"),
        ),
        (
            {"pets_at_home": True},
            {"ok_with_pets": False},
            ("pets", "animali in casa", "non lavora con animali in casa"),
        ),
        ({}, {"smoker": True}, ("smoking", "non fumatrice", "fuma")),
        (
            {"needs_driver": True},
            {"has_driving_license": True},
            ("driver", "patente e auto", "senza auto"),
        ),
        ({}, {"lat": 44.92}, ("within_distance", "a 30 km da lei", "si sposta fino a 20 km")),
        (
            {"needs": frozenset({FunctionalNeed.COGNITIVE_SUPPORT, FunctionalNeed.TRANSFERS})},
            {"skills": frozenset({Skill.MOBILITY})},
            (
                "condition_skills",
                "esperienza con demenza e orientamento, mobilità e trasferimenti",
                "manca demenza e orientamento",
            ),
        ),
    ],
)
def test_each_difference_says_what_was_asked_and_offered(req, changes, expected) -> None:
    request = replace(REQ, **req)
    [diff] = differences(request, _excluded(request, _cg(**changes)))
    assert (diff.filter, diff.requested_it, diff.offered_it) == expected
    assert diff.health_related is (diff.filter is HardFilter.CONDITION_SKILLS)


def test_a_caregiver_without_availability_is_described() -> None:
    result = differences(REQ, _excluded(REQ, _cg(availabilities=())))
    assert [d.filter for d in result] == ["care_type", "schedule_overlap", "period"]
    assert {d.offered_it for d in result} == {"nessuna disponibilità indicata"}


def test_closest_ranks_by_differences_then_skill_then_distance() -> None:
    req = replace(REQ, needs=frozenset({FunctionalNeed.TRANSFERS}))
    skilled = frozenset({Skill.MOBILITY})
    unskilled_near = _cg(1)
    smoker_far = _cg(2, skills=skilled, smoker=True, lat=44.75)
    smoker_near = _cg(3, skills=skilled, smoker=True, lat=44.70)
    two = _cg(4, smoker=True)
    pool = [two, unskilled_near, smoker_far, smoker_near]
    got = closest(apply_hard_filters(req, pool).excluded)
    assert [e.caregiver.id.int for e in got] == [3, 2, 1]


@pytest.mark.parametrize(
    "changes",
    [
        {"status": CaregiverStatus.BUSY},
        {"lat": 45.05},  # 44 km, more than twice the 20 km she accepts
        {"availabilities": (), "smoker": True},  # four differences
    ],
)
def test_far_or_unavailable_caregivers_are_not_alternatives(changes) -> None:
    assert closest([_excluded(REQ, _cg(**changes))]) == []


# --- API, on PostgreSQL --------------------------------------------------------------


@pytest.fixture(scope="module")
def seeded() -> Iterator[None]:
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_ROOT / "migrations"))
    command.upgrade(cfg, "head")
    load_all(generate(42, 200, 30), _municipalities(), now=datetime.now(UTC))
    yield


@pytest.fixture
def session(seeded) -> Iterator[Session]:
    with Session(get_engine()) as s:
        yield s
        s.rollback()


@pytest.fixture
def operator(session: Session) -> Iterator[User]:
    user = User(
        id=uuid.uuid4(),
        email=f"op-{uuid.uuid4().hex[:8]}@example.org",
        full_name="Operatrice Prova",
        role=Role.OPERATOR,
        password_hash="x",
        totp_enabled=True,
        is_active=True,
    )
    session.add(user)
    session.commit()
    app.dependency_overrides[current_user] = lambda: user
    yield user
    app.dependency_overrides.clear()


@pytest.fixture
def outbox(monkeypatch) -> list[tuple[str, str, str]]:  # type: ignore[no-untyped-def]
    sent: list[tuple[str, str, str]] = []
    monkeypatch.setattr(follow_up, "send_email", lambda to, s, b: sent.append((to, s, b)))
    return sent


@pytest.fixture
def stuck(session: Session) -> Iterator[CareRequest]:
    """A request whose search found nobody. Its match is removed so the next test can reuse it."""
    request = _request_with(session, lambda n: n == 0)
    saved = {c: getattr(request, c) for c in REQUEST_TERMS}
    _run(session, request.id, FakeLlm())
    session.expire_all()
    yield request
    session.rollback()
    session.expire_all()
    matches = select(Match.id).where(Match.request_id == request.id)
    session.execute(update(Match).where(Match.id.in_(matches)).values(selected_candidate_id=None))
    session.execute(delete(LlmCall).where(LlmCall.match_id.in_(matches)))
    session.execute(delete(MatchCandidate).where(MatchCandidate.match_id.in_(matches)))
    session.execute(delete(Match).where(Match.request_id == request.id))
    for column, value in saved.items():
        setattr(request, column, value)
    session.commit()


def _terms(r: CareRequest, **changes: object) -> dict[str, object]:
    return {
        "care_type": r.care_type.value,
        "schedule": {
            "weekdays": list(r.weekdays),
            "start_time": r.start_time.isoformat() if r.start_time else None,
            "end_time": r.end_time.isoformat() if r.end_time else None,
        },
        "period": {
            "start": r.start_date.isoformat(),
            "end": r.end_date.isoformat() if r.end_date else None,
        },
        "private_room_available": r.private_room_available,
        "needs_driver": r.needs_driver,
        "pets_at_home": r.care_recipient.pets_at_home,
        "smoking_ok": r.care_recipient.smoking_ok,
        **changes,
    }


def _audit(session: Session, request: CareRequest, action: str) -> list[AuditLog]:
    rows = session.scalars(
        select(AuditLog)
        .where(AuditLog.entity_id == str(request.id), AuditLog.action == action)
        .order_by(AuditLog.id)
    )
    return list(rows)


@pytest.mark.db
def test_alternatives_endpoint_lists_close_caregivers_and_is_audited(
    client: TestClient, session, operator, stuck
) -> None:
    r = client.get(f"/requests/{stuck.id}/alternatives")
    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "no-store"
    body = r.json()
    assert body["matching_now"] == 0 and body["last_contact"] is None
    assert 1 <= len(body["alternatives"]) <= 3
    counts = [len(a["differences"]) for a in body["alternatives"]]
    assert counts == sorted(counts) and counts[0] >= 1
    row = _audit(session, stuck, "request.alternatives_viewed")[-1]
    assert row.actor_user_id == operator.id
    assert row.details == {"caregiver_ids": [a["caregiver_id"] for a in body["alternatives"]]}


@pytest.mark.db
def test_alternatives_measure_from_the_address(
    client: TestClient, session, operator, stuck
) -> None:
    before = client.get(f"/requests/{stuck.id}/alternatives").json()["alternatives"][0]
    recipient = stuck.care_recipient
    home = session.get(Caregiver, uuid.UUID(before["caregiver_id"]))
    town = session.get(Municipality, home.municipality_code)
    recipient.street, recipient.lat, recipient.lon = "Via Prova", town.lat + 0.01, town.lon
    session.commit()
    try:
        after = client.get(f"/requests/{stuck.id}/alternatives").json()["alternatives"]
        same = next(a for a in after if a["caregiver_id"] == before["caregiver_id"])
        assert same["distance_km"] == pytest.approx(1.1, abs=0.05)
    finally:
        recipient.street = recipient.lat = recipient.lon = None
        session.commit()


@pytest.mark.db
def test_email_wraps_the_message_and_is_remembered(
    client: TestClient, session, operator, stuck, outbox
) -> None:
    url = f"/requests/{stuck.id}/family-contact"
    text = "Maria è disponibile solo al mattino."
    r = client.post(url, json={"channel": "email", "message_it": f"  {text} "})
    assert r.status_code == 200, r.text
    [(to, _, body)] = outbox
    assert to == stuck.requester.email
    assert body.startswith(f"Gentile {stuck.requester.first_name},\n\n{text}\n\n")
    [row] = _audit(session, stuck, "request.family_contacted")
    assert row.details == {"channel": "email"}

    r = client.post(url, json={"channel": "phone"})
    assert r.status_code == 200 and len(outbox) == 1
    last = client.get(f"/requests/{stuck.id}/alternatives").json()["last_contact"]
    assert last["channel"] == "phone"


@pytest.mark.db
def test_contact_failures_leave_no_trace(
    client: TestClient, session, operator, stuck, monkeypatch
) -> None:
    before = len(_audit(session, stuck, "request.family_contacted"))
    url = f"/requests/{stuck.id}/family-contact"
    assert client.post(url, json={"channel": "email", "message_it": "  "}).status_code == 422

    def fail(*_: str) -> None:
        raise MailError("down")

    monkeypatch.setattr(follow_up, "send_email", fail)
    assert client.post(url, json={"channel": "email", "message_it": "Ciao"}).status_code == 503
    secret = "testo riservato"
    r = client.post(url, json={"channel": "email", "message_it": secret * 400})
    assert r.status_code == 422 and secret not in r.text
    session.expire_all()
    assert len(_audit(session, stuck, "request.family_contacted")) == before


@pytest.mark.db
def test_editing_the_request_makes_an_alternative_a_real_candidate(
    client: TestClient, session, operator, stuck
) -> None:
    alternatives = client.get(f"/requests/{stuck.id}/alternatives").json()["alternatives"]
    schedule_only = next(
        a for a in alternatives if [d["filter"] for d in a["differences"]] == ["schedule_overlap"]
    )
    caregiver = session.get(Caregiver, uuid.UUID(schedule_only["caregiver_id"]))
    daytime = {AvailabilityType.DAY, AvailabilityType.HOURLY}
    slot = next(
        a
        for a in caregiver.availabilities
        if a.type is stuck.care_type or {a.type, stuck.care_type} <= daytime
    )
    schedule = {
        "weekdays": sorted(slot.weekdays),
        "start_time": slot.start_time.isoformat() if slot.start_time else "08:00:00",
        "end_time": slot.end_time.isoformat() if slot.end_time else "12:00:00",
    }
    r = client.put(f"/requests/{stuck.id}/terms", json=_terms(stuck, schedule=schedule))
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "in_review"
    [row] = _audit(session, stuck, "request.amended")
    assert set(row.details["changed_fields"]) <= {"weekdays", "start_time", "end_time"}

    assert client.get(f"/requests/{stuck.id}/alternatives").json()["matching_now"] >= 1
    match = _run(session, stuck.id, FakeLlm())
    session.expire_all()
    assert session.get(Match, match.id).candidates_after_filters >= 1
    assert session.get(CareRequest, stuck.id).status is RequestStatus.PROPOSED


@pytest.mark.db
def test_edit_rules(client: TestClient, session, operator, stuck) -> None:
    url = f"/requests/{stuck.id}/terms"
    hours = {"weekdays": [1], "start_time": "08:00", "end_time": "08:00"}
    r = client.put(url, json=_terms(stuck, care_type="day", schedule=hours))
    assert r.status_code == 422 and r.json()["detail"] == "start_time and end_time must differ"
    # A start in the past is accepted only when it is the one already saved.
    past = date.today() - timedelta(days=30)
    r = client.put(url, json=_terms(stuck, period={"start": past.isoformat(), "end": None}))
    assert r.status_code == 422
    stuck.start_date, stuck.end_date = past, None
    session.commit()
    assert client.put(url, json=_terms(stuck)).status_code == 200
    # Care needs and contacts cannot be changed here.
    assert client.put(url, json=_terms(stuck, functional_needs=[])).status_code == 422


@pytest.mark.db
@pytest.mark.parametrize("status", [RequestStatus.SUBMITTED, RequestStatus.OUTCOME_SENT])
def test_wrong_state_is_a_conflict(
    client: TestClient, session, operator, stuck, outbox, status
) -> None:
    stuck.status = status
    session.commit()
    base = f"/requests/{stuck.id}"
    message = {"channel": "email", "message_it": "Ciao"}
    assert client.post(f"{base}/family-contact", json=message).status_code == 409
    assert client.put(f"{base}/terms", json=_terms(stuck)).status_code == 409
    assert outbox == []


@pytest.mark.db
def test_unknown_request_is_404(client: TestClient, session, operator) -> None:
    base = f"/requests/{uuid.uuid4()}"
    assert client.get(f"{base}/alternatives").status_code == 404
    assert client.post(f"{base}/family-contact", json={"channel": "phone"}).status_code == 404


def test_new_endpoints_need_a_staff_session(client: TestClient) -> None:
    base = f"/requests/{uuid.uuid4()}"
    assert client.get(f"{base}/alternatives").status_code == 401
    assert client.post(f"{base}/family-contact", json={"channel": "phone"}).status_code == 401
    assert client.put(f"{base}/terms", json={}).status_code == 401


@pytest.mark.db
def test_operators_see_who_fits_after_a_search_without_results(
    client: TestClient, session, operator, stuck, monkeypatch
) -> None:
    def no_llm(*_: object, **__: object) -> None:
        raise AssertionError("LLM called without an operator")

    monkeypatch.setattr("app.llm.client.LlmClient.complete_json", no_llm)

    def listed() -> list[dict[str, object]]:
        session.commit()
        everything = client.get("/todo").json()["compatible_caregivers"]
        return [item for item in everything if item["request_id"] == str(stuck.id)]

    assert listed() == []
    alternatives = client.get(f"/requests/{stuck.id}/alternatives").json()["alternatives"]
    close = next(
        a for a in alternatives if [d["filter"] for d in a["differences"]] == ["schedule_overlap"]
    )
    # A candidate with the right hours: nothing until an operator approves her.
    caregiver = session.get(Caregiver, uuid.UUID(close["caregiver_id"]))
    caregiver.status = CaregiverStatus.CANDIDATE
    caregiver.availabilities.append(
        Availability(
            type=stuck.care_type,
            weekdays=list(range(1, 8)),
            available_from=stuck.start_date,
        )
    )
    assert listed() == []
    caregiver.status = CaregiverStatus.ACTIVE
    jobs = session.scalar(select(func.count()).select_from(Job))
    [item] = listed()
    assert item["caregiver_names"] == [close["caregiver_display_name"]]
    assert listed() == [item]  # looking again does not add another notice
    [row] = session.scalars(
        select(AuditLog)
        .where(AuditLog.action == "todo.listed")
        .order_by(AuditLog.id.desc())
        .limit(1)
    )
    assert str(caregiver.id) in row.details["ids"]
    assert caregiver.last_name not in str(row.details)
    # Nothing starts by itself.
    assert session.scalar(select(func.count()).select_from(Job)) == jobs
    session.refresh(stuck)
    assert stuck.status is RequestStatus.IN_REVIEW

    # The operator runs the search again: the notice has done its work.
    monkeypatch.undo()
    _run(session, stuck.id, FakeLlm())
    session.expire_all()
    assert session.get(CareRequest, stuck.id).status is RequestStatus.PROPOSED
    assert listed() == []

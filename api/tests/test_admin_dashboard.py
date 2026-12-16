from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from app import db
from app.matching.criteria import DEFAULT_WEIGHTS
from app.matching.service import create_match, weights_of
from app.models import Base, CareRequest, LlmCall, Match, ScoringWeights, User
from app.models.enums import LlmPurpose, MatchOutcome, MatchStatus, RequestStatus, Role
from app.synthetic import load
from app.synthetic.generate import _municipalities, generate

WEIGHTS = {k.value: v for k, v in DEFAULT_WEIGHTS.items()}


@pytest.fixture
def seeded():
    # Give concurrent HTTP sessions their own seeded schema. Never wipe shared
    # tables or leave a changed active version behind for pipeline tests.
    engine = db.get_engine()
    name = f"e4_{uuid4().hex}"
    with engine.begin() as conn:
        conn.execute(CreateSchema(name))
    scratch = create_engine(engine.url, connect_args={"options": f"-csearch_path={name}"})
    try:
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(db, "get_engine", lambda: scratch)
            patch.setattr(load, "get_engine", lambda: scratch)
            Base.metadata.create_all(scratch)
            load.load_all(generate(42, 200, 30), _municipalities(), datetime.now(UTC))
            with Session(scratch) as session, session.begin():
                session.add(ScoringWeights(version=1, weights=WEIGHTS, is_active=True))
            yield scratch
    finally:
        scratch.dispose()
        with engine.begin() as conn:
            conn.execute(DropSchema(name, cascade=True))


@pytest.fixture
def admin(seeded, as_role):
    with Session(seeded, expire_on_commit=False) as session:
        actor = as_role(Role.ADMIN)
        actor.id = session.scalar(select(User.id).where(User.role == Role.ADMIN))
        yield session


@pytest.mark.db
def test_dashboard_and_calls(client, admin):
    # The unmodified seed contains no matches or calls.
    assert client.get("/admin/dashboard").json() == {
        "caregivers_by_status": {"active": 149, "candidate": 29, "busy": 22},
        "requests_by_status": {"submitted": 30},
        "matches_last_30d": 0,
        "acceptance_rate": None,
        "avg_match_latency_s": None,
        "llm_cost_usd_last_30d": "0",
    }
    assert client.get("/admin/llm-calls").json() == {"items": [], "total": 0}

    now = datetime.now(UTC)
    old = now - timedelta(days=31)
    request_id = admin.scalar(select(CareRequest.id))
    for created, outcome, seconds in [
        (old, MatchOutcome.DECLINED, 6),
        (now, MatchOutcome.ACCEPTED, 1),
        (now, MatchOutcome.NO_ANSWER, 2),
        (now, None, None),
    ]:
        admin.add(
            Match(
                request_id=request_id,
                created_at=created,
                outcome=outcome,
                weights_version=1,
                status=MatchStatus.COMPLETED if seconds else MatchStatus.QUEUED,
                completed_at=created + timedelta(seconds=seconds) if seconds else None,
                model="demo",
                prompt_version="judge@1",
            )
        )
    for created, cost in [(old, "5"), (now, "0.001002"), (now, "0.000001"), (now, None)]:
        admin.add(
            LlmCall(
                created_at=created,
                purpose=LlmPurpose.JUDGE,
                model="demo",
                prompt_version="judge@1",
                cost_usd=Decimal(cost) if cost else None,
                success=cost is not None,
                error=None if cost else "private@example.org",
            )
        )
    admin.commit()
    data = client.get("/admin/dashboard").json()
    assert data["matches_last_30d"] == 3
    assert data["acceptance_rate"] == 0.5
    assert data["avg_match_latency_s"] == 3
    assert data["llm_cost_usd_last_30d"] == "0.001003"

    pages = [client.get(f"/admin/llm-calls?page={page}&size=2") for page in [1, 2]]
    assert all(p.json()["total"] == 4 and "private" not in p.text for p in pages)
    calls = [call for page in pages for call in page.json()["items"]]
    assert [call["id"] for call in calls] == [
        str(i)
        for i in admin.scalars(
            select(LlmCall.id).order_by(LlmCall.created_at.desc(), LlmCall.id.desc())
        )
    ]
    assert calls[-1]["cost_usd"] == "5.000000"
    assert sum(not call["success"] for call in calls) == 1
    assert client.get(f"/admin/llm-calls?page={10**80}").json() == {"items": [], "total": 4}
    for query in ("size=201", "page=0", "size=%00"):
        assert client.get(f"/admin/llm-calls?{query}").status_code == 422


@pytest.mark.db
def test_versions_are_atomic_and_matches_stay_pinned(client, admin):
    before = client.get("/admin/weights").json()
    request = admin.scalars(select(CareRequest)).first()
    request.status = RequestStatus.IN_REVIEW
    match, _ = create_match(admin, request.id, enqueue=False)
    assert match.weights_version == before["version"]
    changed = dict.fromkeys(WEIGHTS, 0.0) | {"skills_fit": 0.064, "experience": 0.937}

    def save(weights):
        response = client.put("/admin/weights", json={"weights": weights})
        assert response.status_code == 200
        assert response.json()["weights"] == weights
        return response.json()["version"]

    assert save(changed) == before["version"] + 1
    assert client.get("/admin/weights").json()["weights"] == changed
    with ThreadPoolExecutor(max_workers=4) as pool:
        versions = sorted(
            pool.map(save, [WEIGHTS | {"skills_fit": x} for x in (0.249, 0.251, 0.25, 0.25)])
        )
    latest = before["version"] + 5
    assert versions == list(range(latest - 3, latest + 1))
    assert client.get("/admin/weights").json()["version"] == latest
    assert admin.scalars(select(ScoringWeights.version).where(ScoringWeights.is_active)).all() == [
        latest
    ]
    admin.refresh(match)
    assert match.weights_version == before["version"]
    assert weights_of(admin, match.weights_version) == before["weights"]
    events = client.get("/admin/audit").json()["items"]
    assert [e["entity_id"] for e in events if e["action"] == "admin.weights_created"] == [
        str(v) for v in range(latest, latest - 5, -1)
    ]


def test_invalid_weights_are_rejected_without_echo(client, as_role, caplog):
    as_role(Role.ADMIN)
    for body in [
        {},
        {"weights": {}},
        {"weights": {"skills_fit": 1}},
        {"weights": WEIGHTS | {"private@example.org": 0}},
        {"weights": WEIGHTS, "created_by": str(uuid4())},
        {"weights": WEIGHTS | {"skills_fit": -0.01, "experience": 0.41}},
        {"weights": WEIGHTS | {"skills_fit": False, "experience": 0.4}},
        *[
            {"weights": WEIGHTS | {"skills_fit": x}}
            for x in (
                None,
                "",
                "private\0",
                "0.25",
                "NaN",
                "Infinity",
                0.2489,
                0.2511,
                1e308,
                "9" * 100000,
            )
        ],
    ]:
        response = client.put("/admin/weights", json=body)
        assert response.status_code == 422
        assert "private" not in response.text
        assert len(response.content) < 1000
    assert "private" not in caplog.text


@pytest.mark.parametrize("role", [Role.OPERATOR, Role.CAREGIVER])
def test_admin_only(client, as_role, role):
    as_role(role)
    for path in ("weights", "dashboard", "llm-calls"):
        assert client.get(f"/admin/{path}").status_code == 403
    for values in (WEIGHTS, {}):
        assert client.put("/admin/weights", json={"weights": values}).status_code == 403

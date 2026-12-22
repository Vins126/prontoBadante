"""Needs PostgreSQL (DATABASE_URL). Runs in CI against a service container."""

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

pytestmark = pytest.mark.db
API = Path(__file__).resolve().parents[1]


def _cfg() -> Config:
    cfg = Config(str(API / "alembic.ini"))
    cfg.set_main_option("script_location", str(API / "migrations"))
    return cfg


def test_migrations_roundtrip_and_match_models() -> None:
    cfg = _cfg()
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    command.check(cfg)  # raises if models and migrations diverge


def test_synthetic_data_loads(client) -> None:
    from datetime import UTC, datetime

    from app.synthetic.generate import _municipalities, generate
    from app.synthetic.load import load_all

    load_all(generate(3, 30, 5), _municipalities(), now=datetime.now(UTC))
    r = client.get("/reference/municipalities", params={"q": "Bologna"})
    assert r.status_code == 200
    assert r.json()[0] == {
        "istat_code": "037006",
        "name": "Bologna",
        "province": "BO",
        "cap": "40121",
    }


def test_seed_restores_missing_weights_and_keeps_saved_ones(client) -> None:
    from datetime import UTC, datetime

    from sqlalchemy import delete, select, update
    from sqlalchemy.orm import Session

    from app.db import get_engine
    from app.matching.criteria import DEFAULT_WEIGHTS
    from app.models import Match, MatchCandidate, ScoringWeights
    from app.synthetic.generate import _municipalities, generate
    from app.synthetic.load import load_all

    command.upgrade(_cfg(), "head")
    seed = (generate(3, 5, 2), _municipalities())
    with Session(get_engine()) as session:
        session.execute(update(Match).values(selected_candidate_id=None))
        for model in (MatchCandidate, Match, ScoringWeights):
            session.execute(delete(model))
        session.commit()
        active = select(ScoringWeights).where(ScoringWeights.is_active)

        load_all(*seed, now=datetime.now(UTC))
        restored = session.scalars(active).one()
        assert restored.weights == {k.value: v for k, v in DEFAULT_WEIGHTS.items()}

        saved = restored.weights | {"skills_fit": 0.30, "experience": 0.10}
        restored.weights = saved
        session.commit()
        load_all(*seed, now=datetime.now(UTC))
        session.expire_all()
        assert session.scalars(active).one().weights == saved
        restored.weights = {k.value: v for k, v in DEFAULT_WEIGHTS.items()}
        session.commit()


def test_restart_keeps_accounts_2fa_and_requests(client) -> None:
    """`docker compose up` runs the seed every time: only an empty database gets the demo data."""
    from datetime import UTC, datetime

    from sqlalchemy import delete, func, select, update
    from sqlalchemy.orm import Session

    from app.db import get_engine
    from app.models import CareRequest, Match, Municipality, User
    from app.synthetic.generate import _municipalities, generate
    from app.synthetic.load import WIPE_ORDER, load_all, load_if_empty

    command.upgrade(_cfg(), "head")
    seed = (generate(3, 5, 2), _municipalities())
    with Session(get_engine()) as session:
        session.execute(update(Match).values(selected_candidate_id=None))
        for model in WIPE_ORDER:
            session.execute(delete(model))
        session.commit()

        assert load_if_empty(*seed, now=datetime.now(UTC)) is True
        admin = select(User).where(User.email == "admin@example.org")
        user = session.scalars(admin).one()
        user.totp_enabled = True
        user.totp_secret_encrypted = "secret"
        user_id = user.id
        session.delete(session.scalars(select(CareRequest).limit(1)).one())
        session.commit()

        assert load_if_empty(*seed, now=datetime.now(UTC)) is False
        session.expire_all()
        user = session.scalars(admin).one()
        assert (user.id, user.totp_enabled, user.totp_secret_encrypted) == (user_id, True, "secret")
        assert session.scalar(select(func.count()).select_from(CareRequest)) == 1
        assert session.get(Municipality, "037006") is not None

        load_all(*seed, now=datetime.now(UTC))
        session.expire_all()
        assert session.scalars(admin).one().totp_enabled is False
        assert session.scalar(select(func.count()).select_from(CareRequest)) == 2

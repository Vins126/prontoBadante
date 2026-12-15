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
    r = client.get("/reference/municipalities", params={"q": "Bol"})
    assert r.status_code == 200
    assert [m["name"] for m in r.json()] == ["Bologna"]

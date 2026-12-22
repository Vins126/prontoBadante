import pytest
from sqlalchemy import create_engine

from app.models.enums import Skill
from app.routers import health


@pytest.mark.db
def test_health(client) -> None:
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": "ok"}


def test_health_is_503_when_the_database_is_down(client, monkeypatch) -> None:
    # Port 1 refuses the connection: a real driver error, not a mock.
    broken = create_engine("postgresql+psycopg://pb:secret@127.0.0.1:1/none")
    monkeypatch.setattr(health, "get_engine", lambda: broken)
    r = client.get("/health")
    assert r.status_code == 503
    assert r.json() == {"status": "unavailable", "database": "unavailable"}


def test_every_skill_has_an_italian_label(client) -> None:
    body = client.get("/reference/skills").json()
    assert {s["code"] for s in body} == {s.value for s in Skill}
    assert all(s["label_it"] for s in body)

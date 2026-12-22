import os
import uuid

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import sql
from sqlalchemy import make_url

from app.config import Settings


def _use_test_database() -> None:
    """Tests truncate tables: move them from DATABASE_URL to a sibling `<name>_test` database."""
    configured = os.environ.get("DATABASE_URL")
    if not configured:
        return
    url = make_url(configured)
    if not (url.database or "").endswith("_test"):
        url = url.set(database=f"{url.database}_test")
    server = url.set(drivername="postgresql", database="postgres")
    with psycopg.connect(server.render_as_string(hide_password=False), autocommit=True) as conn:
        found = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", [url.database])
        if found.fetchone() is None:
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(url.database or "")))
    os.environ["DATABASE_URL"] = url.render_as_string(hide_password=False)


# Before the app reads its settings: a developer's .env (live LLM, real SMTP) never reaches tests.
Settings.model_config["env_file"] = None
# Same address as the HTTPS test clients: cookies are checked as they are in production.
os.environ["WEB_BASE_URL"] = "https://testserver"
_use_test_database()

from app.main import app  # noqa: E402
from app.models import User  # noqa: E402
from app.models.enums import Role  # noqa: E402
from app.security import current_user  # noqa: E402


def make_user(role: Role) -> User:
    return User(
        id=uuid.uuid4(),
        email=f"{role}@example.org",
        full_name="Test",
        role=role,
        password_hash="x",
        totp_enabled=True,
        is_active=True,
    )


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def as_role():
    """Usage: as_role(Role.OPERATOR) -> authenticates every request as that role."""

    def _set(role: Role) -> User:
        user = make_user(role)
        app.dependency_overrides[current_user] = lambda: user
        return user

    yield _set
    app.dependency_overrides.clear()


def pytest_collection_modifyitems(config, items):
    if os.environ.get("DATABASE_URL"):
        return
    skip = pytest.mark.skip(reason="DATABASE_URL not set")
    for item in items:
        if "db" in item.keywords:
            item.add_marker(skip)

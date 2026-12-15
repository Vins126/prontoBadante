import os
import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models import User
from app.models.enums import Role
from app.security import current_user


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

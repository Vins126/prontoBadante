"""Runtime settings guards."""

import pytest
from pydantic import ValidationError

from app.config import DEV_SECRET_KEY, Settings


@pytest.mark.parametrize("key", ["", DEV_SECRET_KEY])
def test_production_refuses_a_public_secret_key(key: str) -> None:
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(app_env="production", secret_key=key)


def test_production_accepts_a_private_key_and_development_the_default() -> None:
    assert Settings(app_env="production", secret_key="a-private-test-value").app_env == "production"
    assert Settings(app_env="development", secret_key=DEV_SECRET_KEY).app_env == "development"

"""Runtime settings guards."""

import pytest
from pydantic import ValidationError

from app.config import API_DIR, DEV_SECRET_KEY, Settings


@pytest.mark.parametrize("key", ["", DEV_SECRET_KEY])
def test_production_refuses_a_public_secret_key(key: str) -> None:
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(app_env="production", secret_key=key)


def test_production_accepts_a_private_key_and_development_the_default() -> None:
    assert Settings(app_env="production", secret_key="a-private-test-value").app_env == "production"
    assert Settings(app_env="development", secret_key=DEV_SECRET_KEY).app_env == "development"


def test_env_files_do_not_depend_on_the_working_directory() -> None:
    import importlib.util

    from app import config

    # A fresh import: conftest.py disables the files on the class that the tests use.
    spec = importlib.util.spec_from_file_location("config_copy", config.__file__)
    copy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(copy)
    root_env, api_env = copy.Settings.model_config["env_file"]
    assert root_env.is_absolute() and api_env.is_absolute()
    assert root_env.parent == api_env.parent.parent == copy.API_DIR.parent
    assert (copy.API_DIR / "pyproject.toml").exists()


def test_web_port_moves_the_web_address(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("WEB_PORT", raising=False)
    monkeypatch.delenv("WEB_BASE_URL", raising=False)
    example = (API_DIR.parent / ".env.example").read_text("utf-8")
    env = tmp_path / ".env"
    env.write_text(example.replace("WEB_PORT=3000", "WEB_PORT=3100"), "utf-8")
    assert Settings(_env_file=env).web_base_url == "http://localhost:3100"


def test_cors_accepts_both_local_names_only_in_development() -> None:
    local = Settings(web_base_url="http://localhost:3100/")
    assert local.cors_origins == ["http://localhost:3100", "http://127.0.0.1:3100"]
    assert Settings(web_base_url="https://demo.example.org").cors_origins == [
        "https://demo.example.org"
    ]
    production = Settings(
        app_env="production",
        secret_key="a-private-test-value",
        web_base_url="http://localhost:3000",
    )
    assert production.cors_origins == ["http://localhost:3000"]


def test_smtp_login_needs_tls() -> None:
    with pytest.raises(ValidationError, match="SMTP_TLS"):
        Settings(smtp_user="someone")
    assert Settings(smtp_user="someone", smtp_tls="starttls").smtp_tls == "starttls"


@pytest.mark.parametrize(
    ("env", "address", "secure"),
    [
        ("development", "http://localhost:3100", False),
        ("development", "http://127.0.0.1:3000", False),
        ("development", "https://localhost:3000", True),
        ("development", "http://demo.example.org", True),
        ("development", "http://localhost.example.org", True),
        ("production", "http://localhost:3000", True),
        ("production", "https://demo.example.org", True),
    ],
)
def test_cookies_are_secure_except_on_plain_http_localhost(env, address, secure) -> None:
    settings = Settings(app_env=env, web_base_url=address, secret_key="a-private-test-value")
    assert settings.secure_cookies is secure

"""The API contract: OpenAPI file in sync, forbidden criteria absent, pending endpoints honest."""

import json
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.main import app
from app.models import Base
from app.models.enums import Role
from app.routers import pending

OPENAPI = Path(__file__).resolve().parents[1] / "openapi.json"
FORBIDDEN = ("nationality", "nazionalit", "religion", "religione", "ethnic", "etnia", "race")


def test_openapi_file_is_up_to_date() -> None:
    committed = json.loads(OPENAPI.read_text(encoding="utf-8"))
    assert committed == app.openapi(), "run: uv run python scripts/export_openapi.py"


def test_no_forbidden_selection_criteria_in_db_schema() -> None:
    # art. 10 D.Lgs. 276/2003. "religious_practices_to_respect" is the recipient's own
    # practices to be respected, not a property of the caregiver: explicitly allowed.
    allowed = {"religious_practices_to_respect", "religious_respect"}
    for table in Base.metadata.tables.values():
        for column in table.columns:
            name = column.name.lower()
            if name in allowed:
                continue
            assert not any(f in name for f in FORBIDDEN), f"{table.name}.{column.name}"


def test_no_forbidden_fields_in_caregiver_api_schemas() -> None:
    schemas = app.openapi()["components"]["schemas"]
    for name, schema in schemas.items():
        if not name.startswith("Caregiver"):
            continue
        for prop in schema.get("properties", {}):
            assert not any(f in prop.lower() for f in FORBIDDEN), f"{name}.{prop}"


def test_pending_helper_answers_501_with_spec() -> None:
    # E3 implemented the last 501 endpoint; the helper stays for future contract stubs.
    with pytest.raises(HTTPException) as caught:
        pending("X1-example.md")
    assert caught.value.status_code == 501
    assert caught.value.detail == "Not implemented yet: docs/specs/X1-example.md"


def test_staff_endpoints_require_auth(client) -> None:
    assert client.get("/requests").status_code == 401


def test_admin_endpoints_reject_operators(client, as_role) -> None:
    as_role(Role.OPERATOR)
    assert client.get("/admin/weights").status_code == 403


def test_public_form_constraints_are_published() -> None:
    schemas = app.openapi()["components"]["schemas"]
    application = schemas["CaregiverApplicationIn"]["properties"]
    qualification = schemas["QualificationIn"]["properties"]
    assert qualification["issuer"]["maxLength"] == 200
    assert {"type": "string", "maxLength": 200} in qualification["title"]["anyOf"]
    assert application["cooking_styles"]["items"]["maxLength"] == 40
    assert application["password"]["maxLength"] == 128
    assert schemas["LoginIn"]["properties"]["password"]["maxLength"] == 128
    assert schemas["Schedule"]["properties"]["weekdays"]["uniqueItems"] is True
    for model in ("CaregiverApplicationIn", "RequesterIn", "CareRecipientIn"):
        for field in ("first_name", "last_name"):
            if field in schemas[model]["properties"]:
                assert schemas[model]["properties"][field]["pattern"] == r"\S"


def test_invalid_login_does_not_echo_password(client, caplog) -> None:
    for password in ("", "x" * 129, "x" * 1_048_576, "example\x00password"):
        response = client.post(
            "/auth/login", json={"email": "demo@example.org", "password": password}
        )
        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", "password"]
        assert "input" not in response.json()["detail"][0]
        assert len(response.content) < 500
        if password:
            assert password not in caplog.text

    response = client.post("/auth/login", json={"password": "synthetic-password"})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "email"]
    assert "synthetic-password" not in response.text

    # Text in ctx (an email validator reason) can quote the input: only numeric limits stay.
    response = client.post(
        "/auth/login", json={"email": "someone@private-domain", "password": "x" * 12}
    )
    assert response.status_code == 422
    assert "private-domain" not in response.text

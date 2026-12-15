"""The API contract: OpenAPI file in sync, forbidden criteria absent, pending endpoints honest."""

import json
from pathlib import Path

from app.main import app
from app.models import Base
from app.models.enums import Role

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


def test_pending_endpoints_answer_501_with_spec(client, as_role) -> None:
    as_role(Role.OPERATOR)
    r = client.get("/requests")
    assert r.status_code == 501
    assert "docs/specs/E2-request-queue.md" in r.json()["detail"]


def test_staff_endpoints_require_auth(client) -> None:
    assert client.get("/requests").status_code == 401


def test_admin_endpoints_reject_operators(client, as_role) -> None:
    as_role(Role.OPERATOR)
    assert client.get("/admin/weights").status_code == 403

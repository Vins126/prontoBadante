"""The access log for the admin: filters and names (#98)."""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.orm import Session

from app.db import get_engine
from app.models import AuditLog, User
from app.models.enums import Role

pytestmark = pytest.mark.db


@pytest.fixture
def rows(client, as_role) -> dict[str, uuid.UUID]:
    """One person looked at twice by Ada and once by a family, around midnight in Italy."""
    as_role(Role.ADMIN)
    entity = uuid.uuid4()
    with Session(get_engine()) as session, session.begin():
        ada = User(
            email=f"{entity}@example.org", full_name="Ada", password_hash="x", role=Role.OPERATOR
        )
        session.add(ada)
        session.flush()
        for actor, action, at in (
            (ada.id, "caregiver.viewed", datetime(2026, 3, 9, 22, 59, tzinfo=UTC)),
            (ada.id, "caregiver.updated", datetime(2026, 3, 9, 23, 1, tzinfo=UTC)),
            (None, "caregiver.viewed", datetime(2026, 3, 11, 9, tzinfo=UTC)),
        ):
            session.add(
                AuditLog(
                    at=at,
                    actor_user_id=actor,
                    actor_kind="user" if actor else "family",
                    action=action,
                    entity_type="caregiver",
                    entity_id=str(entity),
                )
            )
        return {"entity": entity, "ada": ada.id}


def _find(client, **params):
    answer = client.get("/admin/audit", params=params)
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["total"] == len(body["items"])
    return [(item["actor_name"], item["action"]) for item in body["items"]]


def test_filters(client, rows) -> None:
    viewed, updated = ("Ada", "caregiver.viewed"), ("Ada", "caregiver.updated")
    family = (None, "caregiver.viewed")
    entity = {"entity_id": rows["entity"]}
    assert _find(client, **entity) == [family, updated, viewed]
    assert _find(client, actor_id=rows["ada"]) == [updated, viewed]
    assert _find(client, action="caregiver.viewed", **entity) == [family, viewed]
    # Days in Italy: 23:01 UTC on the 9th is already the 10th.
    assert _find(client, to_day="2026-03-09", **entity) == [viewed]
    assert _find(client, from_day="2026-03-10", to_day="2026-03-10", **entity) == [updated]
    assert _find(client, from_day="2026-03-11", **entity) == [family]


@pytest.mark.parametrize(
    "params",
    [{"action": "x' or 1=1"}, {"actor_id": "Ada"}, {"entity_id": "x"}, {"from_day": "ieri"}],
)
def test_bad_filters_are_422(client, rows, params) -> None:
    assert client.get("/admin/audit", params=params).status_code == 422

"""Request validation should identify the problem without returning submitted data."""

import logging

import pytest

from app.models.enums import Role


@pytest.mark.parametrize(
    ("path", "body", "field"),
    [
        ("/auth/login", {"password": "r5-demo"}, ["password"]),
        ("/admin/users", {"password": "r5-demo"}, ["password"]),
        ("/caregivers/applications", {"password": "r5-demo"}, ["password"]),
        ("/family/requests", {"requester": {"phone": "r5-demo"}}, ["requester", "phone"]),
    ],
)
def test_form_errors_omit_rejected_values_and_missing_field_inputs(
    client, as_role, caplog, path, body, field
) -> None:
    if path == "/admin/users":
        as_role(Role.ADMIN)
    with caplog.at_level(logging.INFO):
        response = client.post(path, json=body)

    assert response.status_code == 422
    errors = response.json()["detail"]
    assert any(error["loc"] == ["body", *field] for error in errors)
    # Missing fields normally include the entire submitted object as input.
    assert any(error["type"] == "missing" for error in errors)
    assert all("input" not in error for error in errors)
    assert "r5-demo" not in response.text
    assert "r5-demo" not in caplog.text


def test_admin_password_error_preserves_validation_metadata(client, as_role) -> None:
    as_role(Role.ADMIN)
    response = client.post(
        "/admin/users",
        json={
            "email": "staff@example.org",
            "full_name": "Test",
            "role": "operator",
            "password": "shortsecret",
        },
    )
    assert response.status_code == 422
    assert response.json()["detail"] == [
        {
            "type": "string_too_short",
            "loc": ["body", "password"],
            "msg": "String should have at least 12 characters",
            "ctx": {"min_length": 12},
        }
    ]


def test_admin_error_does_not_quote_email_domain_or_unknown_field(client, as_role) -> None:
    as_role(Role.ADMIN)
    response = client.post(
        "/admin/users", json={"email": "test@private💌domain.org", "unknown-private-key": True}
    )
    assert response.status_code == 422
    assert "private" not in response.text


def test_invalid_mapping_key_is_hidden_in_key_and_value_errors(client, as_role) -> None:
    as_role(Role.ADMIN)
    response = client.put("/admin/weights", json={"weights": {"private-key": "private-value"}})
    assert response.status_code == 422
    assert "private" not in response.text
    assert len(response.json()["detail"]) == 2


def test_invalid_uuid_does_not_quote_rejected_character(client, as_role) -> None:
    as_role(Role.OPERATOR)
    response = client.get("/requests/!")
    assert response.status_code == 422
    assert "!" not in response.text
    error = response.json()["detail"][0]
    assert error["loc"] == ["path", "request_id"]
    assert error["type"] == "uuid_parsing"


def test_non_json_body_is_discarded_before_encoding(client, as_role) -> None:
    as_role(Role.ADMIN)
    response = client.post(
        "/admin/users", content=b"private\xff", headers={"Content-Type": "application/octet-stream"}
    )
    assert response.status_code == 422
    assert "private" not in response.text
    assert "input" not in response.json()["detail"][0]

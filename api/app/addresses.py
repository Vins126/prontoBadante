"""Mapping between the address in the forms and the columns that store it."""

from collections.abc import Mapping
from typing import Any

from app.models import Caregiver, CareRecipient, Municipality
from app.models.geo import AddressMixin
from app.schemas.common import AddressIn


def address_columns(address: AddressIn | None) -> dict[str, Any]:
    """Keyword arguments for an ORM model with `AddressMixin`."""
    if address is None:
        return {}
    return {
        "street": address.street.strip(),
        "house_number": (address.house_number or "").strip() or None,
        "postal_code": address.postal_code,
        "lat": address.lat,
        "lon": address.lon,
    }


def address_of(row: AddressMixin) -> AddressIn | None:
    if row.street is None or row.lat is None or row.lon is None:
        return None
    return AddressIn(
        street=row.street,
        house_number=row.house_number,
        postal_code=row.postal_code,
        lat=row.lat,
        lon=row.lon,
    )


def point_of(row: AddressMixin, municipality: Municipality) -> tuple[float, float]:
    """The address when we have it, otherwise the centre of the municipality."""
    if row.lat is None or row.lon is None:
        return municipality.lat, municipality.lon
    return row.lat, row.lon


def caregiver_point(
    caregiver: Caregiver, recipient: CareRecipient, towns: Mapping[str, Municipality]
) -> tuple[float, float]:
    """Where the caregiver starts from, for the distance to this care recipient."""
    if (
        caregiver.max_distance_km == 0
        and caregiver.municipality_code == recipient.municipality_code
    ):
        # Radius 0 means "only my municipality", not "only my house".
        return point_of(recipient, towns[recipient.municipality_code])
    return point_of(caregiver, towns[caregiver.municipality_code])

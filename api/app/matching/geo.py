"""Great-circle distances between municipality centroids (no PostGIS, no exact addresses).

`haversine_km` is the reference implementation, used by the hard filters.
`haversine_km_sql` builds the same formula as a SQL expression, so the worker can pre-filter
caregivers by distance inside PostgreSQL before loading them. Both use the same Earth radius,
so the two agree to floating point precision.
"""

import math

from sqlalchemy import Float, func, literal
from sqlalchemy.sql.elements import ColumnElement

EARTH_RADIUS_KM = 6371.0088  # IUGG mean Earth radius

SqlNumber = ColumnElement[float] | float


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distance in km between two (lat, lon) points given in decimal degrees."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlmb / 2) ** 2
    a = min(1.0, max(0.0, a))  # guard against rounding just outside asin's domain
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def _sql(value: SqlNumber) -> ColumnElement[float]:
    if isinstance(value, ColumnElement):
        return value
    return literal(float(value), Float)


def haversine_km_sql(
    lat1: SqlNumber, lon1: SqlNumber, lat2: SqlNumber, lon2: SqlNumber
) -> ColumnElement[float]:
    """The same distance as a SQL expression; arguments are columns or plain numbers.

    Example (caregivers within their own radius of a request's municipality)::

        cg_town = aliased(Municipality)
        dist = haversine_km_sql(req_lat, req_lon, cg_town.lat, cg_town.lon)
        select(Caregiver).join(cg_town, ...).where(dist <= Caregiver.max_distance_km)
    """
    phi1 = func.radians(_sql(lat1))
    phi2 = func.radians(_sql(lat2))
    dphi = func.radians(_sql(lat2) - _sql(lat1))
    dlmb = func.radians(_sql(lon2) - _sql(lon1))
    a = func.power(func.sin(dphi / 2), 2) + func.cos(phi1) * func.cos(phi2) * func.power(
        func.sin(dlmb / 2), 2
    )
    a_clamped = func.least(literal(1.0, Float), func.greatest(literal(0.0, Float), a))
    expr: ColumnElement[float] = 2 * EARTH_RADIUS_KM * func.asin(func.sqrt(a_clamped))
    return expr

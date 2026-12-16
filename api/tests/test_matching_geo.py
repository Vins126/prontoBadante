import math

import pytest
from hypothesis import given
from hypothesis import strategies as st
from sqlalchemy import Float, column, select, values
from sqlalchemy.dialects import postgresql

from app.matching.geo import EARTH_RADIUS_KM, haversine_km, haversine_km_sql

lat = st.floats(min_value=-90, max_value=90, allow_nan=False)
lon = st.floats(min_value=-180, max_value=180, allow_nan=False)

BOLOGNA = (44.4949, 11.3426)
MODENA = (44.6471, 10.9252)


def test_same_point_is_zero() -> None:
    assert haversine_km(*BOLOGNA, *BOLOGNA) == 0


def test_one_degree_of_latitude() -> None:
    assert haversine_km(0, 0, 1, 0) == pytest.approx(EARTH_RADIUS_KM * math.pi / 180)


def test_known_distance_bologna_modena() -> None:
    assert haversine_km(*BOLOGNA, *MODENA) == pytest.approx(37.2, abs=0.5)


def test_antipodes_are_half_circumference() -> None:
    assert haversine_km(0, 0, 0, 180) == pytest.approx(math.pi * EARTH_RADIUS_KM)


@given(lat, lon, lat, lon)
def test_symmetric_and_bounded(la1: float, lo1: float, la2: float, lo2: float) -> None:
    d = haversine_km(la1, lo1, la2, lo2)
    assert 0 <= d <= math.pi * EARTH_RADIUS_KM + 1e-9
    assert d == pytest.approx(haversine_km(la2, lo2, la1, lo1), abs=1e-9)


def test_sql_expression_compiles_for_postgres() -> None:
    p = values(column("lat", Float), column("lon", Float), name="p").data([BOLOGNA])
    sql = str(
        select(haversine_km_sql(p.c.lat, p.c.lon, *MODENA)).compile(dialect=postgresql.dialect())
    )
    for fn in ("asin", "sqrt", "radians", "least", "greatest"):
        assert fn in sql.lower()
    assert "p.lat" in sql


@pytest.mark.db
def test_sql_expression_matches_python() -> None:
    from app.db import get_engine

    points = [
        (*BOLOGNA, *MODENA),
        (*BOLOGNA, *BOLOGNA),
        (0.0, 0.0, 0.0, 180.0),
        (45.07, 7.69, 40.85, 14.27),  # Torino - Napoli
        (-33.9, 151.2, 51.5, -0.13),
    ]
    p = values(
        column("lat1", Float),
        column("lon1", Float),
        column("lat2", Float),
        column("lon2", Float),
        name="p",
    ).data(points)
    with get_engine().connect() as conn:
        cols = select(p.c.lat1, p.c.lon1, p.c.lat2, p.c.lon2)
        mixed = select(haversine_km_sql(p.c.lat1, p.c.lon1, MODENA[0], MODENA[1]))
        rows = conn.execute(
            cols.add_columns(haversine_km_sql(p.c.lat1, p.c.lon1, p.c.lat2, p.c.lon2))
        ).all()
        mixed_rows = conn.execute(mixed).scalars().all()
    assert len(rows) == len(points)
    for la1, lo1, la2, lo2, d in rows:
        assert d == pytest.approx(haversine_km(la1, lo1, la2, lo2), abs=1e-6)
    for (la1, lo1, _, _), d in zip(points, mixed_rows, strict=True):
        assert d == pytest.approx(haversine_km(la1, lo1, *MODENA), abs=1e-6)

"""The full ISTAT list and the search behind the "comune" fields."""

import csv

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.orm import Session

from app import municipalities
from app.db import get_engine
from app.matching.geo import haversine_km
from app.models import Municipality
from app.synthetic.generate import MUNICIPALITIES_CSV as DEMO_CSV
from tests.test_db import API


def test_full_list_is_complete_and_well_formed() -> None:
    rows = municipalities.all_municipalities()
    assert len(rows) > 7800
    assert len({r["istat_code"] for r in rows}) == len(rows)
    for r in rows:
        assert len(r["istat_code"]) == 6 and len(r["province"]) == 2, r
        assert r["name"] and len(r["name"]) <= 120 and len(r["region"]) <= 60, r
        assert all(len(cap) == 5 and cap.isdigit() for cap in r["caps"].split()), r
        assert r["cap"] in r["caps"].split(), r
        assert 35 < float(r["lat"]) < 47.2 and 6.5 < float(r["lon"]) < 18.6, r


def test_demo_towns_agree_with_the_full_list() -> None:
    full = {r["istat_code"]: r for r in municipalities.all_municipalities()}
    with DEMO_CSV.open(encoding="utf-8", newline="") as handle:
        for demo in csv.DictReader(handle):
            row = full[demo["istat_code"]]
            assert (demo["name"], demo["province"]) == (row["name"], row["province"])
            assert demo["cap"] in row["caps"].split()
            points = [float(r[k]) for r in (demo, row) for k in ("lat", "lon")]
            assert haversine_km(*points) < 3


@pytest.fixture(scope="module")
def loaded() -> None:
    cfg = Config(str(API / "alembic.ini"))
    cfg.set_main_option("script_location", str(API / "migrations"))
    command.upgrade(cfg, "head")
    municipalities.main()
    municipalities.main()  # repeating it is safe


@pytest.mark.db
@pytest.mark.parametrize(
    ("query", "first"),
    [
        ("Roma", "Roma"),
        ("milano", "Milano"),
        ("Forli", "Forlì"),
        ("FORLÌ", "Forlì"),
        ("Reggio Emilia", "Reggio nell'Emilia"),
        ("reggio nell emilia", "Reggio nell'Emilia"),
        ("L'Aquila", "L'Aquila"),
        ("l\u2019aquila", "L'Aquila"),  # the curly apostrophe of phone keyboards
        ("aquila", "Aquila d'Arroscia"),  # the name starts with it: before "L'Aquila"
        ("Bozen", "Bolzano/Bozen"),
        ("weinstrasse eppan", "Appiano sulla strada del vino/Eppan an der Weinstraße"),
        ("40121", "Bologna"),
        ("40139", "Bologna"),
        ("00184", "Roma"),
    ],
)
def test_search_finds_the_town_people_mean(client, loaded, query: str, first: str) -> None:
    response = client.get("/reference/municipalities", params={"q": query})
    assert response.status_code == 200
    assert response.json()[0]["name"] == first


@pytest.mark.db
@pytest.mark.parametrize("query", ["%%", "__", "--", "\x00\x00", "zzzz", "99999", "Roma%"])
def test_search_treats_symbols_as_text(client, loaded, query: str) -> None:
    response = client.get("/reference/municipalities", params={"q": query})
    assert response.status_code == 200
    assert [m["name"] for m in response.json()][:1] == (["Roma"] if query == "Roma%" else [])


@pytest.mark.db
def test_accents_in_the_table_are_all_searchable(loaded) -> None:
    """Every name is found by its own unaccented words: no letter is missing from the mapping."""
    with Session(get_engine()) as session:
        for name in (
            r["name"] for r in municipalities.all_municipalities() if not r["name"].isascii()
        ):
            found = municipalities.search_municipalities(
                session, " ".join(municipalities._words(name)), 5
            )
            assert name in [m.name for m in found]
        assert session.get(Municipality, "058091").name == "Roma"

"""Street search on Photon (ADR 0007): mapping, fallbacks and privacy. No network."""

import logging
from typing import Any

import httpx
import pytest

from app import geocoding
from app.addresses import point_of
from app.models import Caregiver, Municipality
from app.routers.reference import address_limiter

MODENA = (44.6471, 10.9252)


def feature(point: tuple[float, float] = MODENA, **props: Any) -> dict[str, Any]:
    base = {"type": "street", "name": "Via Emilia Est", "city": "Modena", "postcode": "41121"}
    return {
        "geometry": {"type": "Point", "coordinates": [point[1], point[0]]},
        "properties": base | props,
    }


@pytest.fixture(autouse=True)
def clear_limiter() -> None:
    address_limiter.clear()


@pytest.fixture
def photon(monkeypatch: pytest.MonkeyPatch):
    """photon([features]) answers with them; photon(exception) fails. Returns the calls."""
    calls: list[tuple[str, dict[str, Any]]] = []

    def install(answer: Any) -> list[tuple[str, dict[str, Any]]]:
        def get(url: str, *, params: dict[str, Any], timeout: float) -> httpx.Response:
            calls.append((url, params))
            if isinstance(answer, Exception):
                raise answer
            body = {"features": answer} if isinstance(answer, list) else answer
            return httpx.Response(200, json=body, request=httpx.Request("GET", url))

        monkeypatch.setattr(geocoding.httpx, "get", get)
        return calls

    return install


def search(client, query: str = "via emilia est, modena"):
    return client.post("/reference/addresses/search", json={"query": query})


def test_street_has_its_istat_municipality(client, photon) -> None:
    calls = photon([feature()])
    response = search(client)
    assert response.status_code == 200
    assert response.json() == [
        {
            "street": "Via Emilia Est",
            "house_number": None,
            "postal_code": "41121",
            "municipality": {
                "istat_code": "036023",
                "name": "Modena",
                "province": "MO",
                "cap": response.json()[0]["municipality"]["cap"],
            },
            "lat": MODENA[0],
            "lon": MODENA[1],
        }
    ]
    assert calls[0][0].endswith("/api") and "bbox" in calls[0][1]


def test_one_entry_per_street_with_the_point_of_the_house(client, photon) -> None:
    house = {"type": "house", "name": None, "street": "Via Emilia Est", "housenumber": "100"}
    photon([feature(), feature(postcode="41100"), feature((44.63, 10.95), **house)])
    found = search(client, "via emilia est 100 modena").json()
    assert [(a["house_number"], a["lat"]) for a in found] == [("100", 44.63)]
    # Another number of the street does not answer for the one that was typed.
    found = search(client, "via emilia est 7 modena").json()
    assert [a["house_number"] for a in found] == ["7"]


def test_withdrawn_postal_codes_are_dropped(client, photon) -> None:
    photon([feature(postcode="41100")])
    assert search(client).json()[0]["postal_code"] is None


@pytest.mark.parametrize(
    ("query", "street", "number", "towns"),
    [
        ("via emilia 100, 41121 Modena (MO)", "via emilia", "100", ["Modena"]),
        ("via roma 1 reggio emilia", "via roma", "1", ["Reggio nell'Emilia"]),
        ("via dante 5 bolzano", "via dante", "5", ["Bolzano/Bozen"]),
        ("via cavour samone", "via cavour", None, ["Samone", "Samone"]),
        ("via cavour samone tn", "via cavour", None, ["Samone"]),
        ("via roma", "via roma", None, []),
        ("via vittorio veneto 3", "via vittorio veneto", "3", []),
    ],
)
def test_parse(query, street, number, towns) -> None:
    typed = geocoding.parse(query)
    assert (typed.street, typed.house_number) == (street, number)
    assert [t["name"] for t in typed.towns] == towns


def test_whole_words_come_before_beginnings(client, photon) -> None:
    photon([feature(name="Via Romania"), feature(name="Via Roma")])
    found = search(client, "via roma, modena").json()
    assert [a["street"] for a in found] == ["Via Roma", "Via Romania"]


def test_shops_with_a_similar_name_are_not_streets(client, photon) -> None:
    shop = {"type": "house", "name": "Farmacia Emilia", "street": "Via Galvani"}
    photon([feature(**shop), feature()])
    assert [a["street"] for a in search(client).json()] == ["Via Emilia Est"]


@pytest.mark.parametrize(
    ("query", "street", "expected"),
    [
        ("via emilia est 100, modena", "Via Emilia Est", "100"),
        ("via emilia est 100/B modena", "Via Emilia Est", "100/B"),
        ("via emilia est 12a, modena", "Via Emilia Est", "12a"),
        ("via emilia est 41121 modena", "Via Emilia Est", None),
        ("via 25 aprile modena", "Via 25 Aprile", None),
        ("via 25 aprile 7 modena", "Via 25 Aprile", "7"),
        ("via emilia est modena", "Via Emilia Est", None),
    ],
)
def test_typed_number_is_kept_when_the_map_lacks_it(
    client, photon, query, street, expected
) -> None:
    photon([feature(name=street)])
    assert search(client, query).json()[0]["house_number"] == expected


def test_same_name_takes_the_nearest_town_and_unknown_places_are_skipped(client, photon) -> None:
    # Two Italian municipalities are called Samone: one near Trento, one near Turin.
    photon(
        [
            feature((46.08, 11.52), city="Samone"),
            feature((45.45, 7.84), city="Samone"),
            feature(city="Atlantide"),
            feature((41.9, 12.5), city="Modena"),  # Rome: the name does not fit the point
            feature(city=None),
        ]
    )
    assert [a["municipality"]["province"] for a in search(client, "via emilia est").json()] == [
        "TN",
        "TO",
    ]


def test_nearby_uses_the_position(client, photon) -> None:
    calls = photon([feature()])
    body = {"lat": MODENA[0], "lon": MODENA[1]}
    found = client.post("/reference/addresses/nearby", json=body).json()
    assert found[0]["street"] == "Via Emilia Est"
    assert calls[0][0].endswith("/reverse")
    assert (calls[0][1]["lat"], calls[0][1]["lon"]) == MODENA


@pytest.mark.parametrize(
    "failure",
    [httpx.ConnectError("refused"), httpx.ReadTimeout("slow"), {"message": "starting"}],
    ids=["down", "slow", "unexpected"],
)
def test_no_answer_is_503(client, photon, failure) -> None:
    photon(failure)
    assert search(client).status_code == 503


def test_without_a_configured_server_nothing_is_called(client, photon, monkeypatch) -> None:
    calls = photon([feature()])
    monkeypatch.setattr(geocoding.get_settings(), "geocoder_url", "")
    assert search(client).status_code == 503
    assert calls == []


def test_the_address_is_never_logged_or_echoed(client, caplog, monkeypatch) -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(500))
    real_client = httpx.Client(transport=transport)
    monkeypatch.setattr(geocoding.httpx, "get", real_client.get)
    with caplog.at_level(logging.INFO):
        failed = search(client, "via segretissima 1, modena")
        invalid = search(client, "segretissima " * 40)
    assert (failed.status_code, invalid.status_code) == (503, 422)
    assert "segretissima" not in caplog.text + failed.text + invalid.text


def test_searches_are_rate_limited(client, photon) -> None:
    photon([])
    codes = [search(client).status_code for _ in range(address_limiter.limit + 1)]
    assert set(codes[:-1]) == {200}
    assert codes[-1] == 429


def test_point_is_the_address_or_the_town_centre() -> None:
    town = Municipality(lat=44.0, lon=11.0)
    assert point_of(Caregiver(), town) == (44.0, 11.0)
    assert point_of(Caregiver(lat=44.5, lon=11.5), town) == (44.5, 11.5)


def test_is_near_municipality() -> None:
    assert geocoding.is_near_municipality("036023", *MODENA)
    assert not geocoding.is_near_municipality("036023", 41.9, 12.5)
    assert not geocoding.is_near_municipality("999999", *MODENA)

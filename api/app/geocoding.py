"""Street search for the forms, on our own Photon server (OpenStreetMap data, ADR 0007).

Only this module talks to Photon. Addresses are personal data: they never go to a public
geocoder and are never logged, so the endpoints take them in the request body, not in the URL.
"""

import logging
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import lru_cache
from typing import Any

import httpx

from app.config import get_settings
from app.matching.geo import haversine_km
from app.municipalities import all_municipalities, words
from app.schemas.reference import AddressOut, MunicipalityOut

# httpx logs whole URLs at INFO, and Photon takes the searched address in the URL.
logging.getLogger("httpx").setLevel(logging.WARNING)

TIMEOUT_S = 3.0
MAX_RESULTS = 6
# Nearest known address to a phone's position: farther than this it is somebody else's street.
NEARBY_RADIUS_KM = 0.3
# A real address is this close to the centre of its municipality (Rome, the largest: ~35 km).
MAX_KM_FROM_CENTRE = 50.0
_CAP = re.compile(r"\d{5}")
_HOUSE_NUMBER = re.compile(r"\d{1,4}(?:\s?/\s?\w{1,3}|[a-z])?", re.IGNORECASE)
_LAST_NUMBER = re.compile(
    rf"^(?P<street>.*\D.*?)[\s,]+(?:n\.?\s?)?(?P<number>{_HOUSE_NUMBER.pattern})$", re.IGNORECASE
)
# Words left out of town names in daily use: "Reggio Emilia" is "Reggio nell'Emilia".
_LINKING_WORDS = {"di", "del", "della", "dell", "nel", "nell", "in", "sul", "sull", "a", "d"}
# Words that say nothing about which street it is.
_STREET_TYPES = frozenset(
    words(
        "via viale vicolo piazza piazzale piazzetta corso strada largo contrada localita borgo "
        "calle statale provinciale comunale san santa santo don dei del della delle degli"
    )
)


class GeocoderUnavailableError(RuntimeError):
    """Photon is not running or did not answer: the forms fall back to the municipality."""


def _short(name_words: list[str]) -> tuple[str, ...]:
    return tuple(w for w in name_words if w not in _LINKING_WORDS)


@lru_cache
def _by_name() -> dict[tuple[str, ...], list[dict[str, str]]]:
    index: dict[tuple[str, ...], list[dict[str, str]]] = {}
    for row in all_municipalities():
        # Bilingual towns answer to each name: "Bolzano/Bozen", "Bolzano", "Bozen".
        for name in {row["name"], *re.split(r"/| - ", row["name"])}:
            index.setdefault(_short(words(name)), []).append(row)
    return index


def _centre_distance(row: Mapping[str, str], lat: float, lon: float) -> float:
    return haversine_km(lat, lon, float(row["lat"]), float(row["lon"]))


def is_near_municipality(istat_code: str, lat: float, lon: float) -> bool:
    row = next((r for r in all_municipalities() if r["istat_code"] == istat_code), None)
    return row is not None and _centre_distance(row, lat, lon) <= MAX_KM_FROM_CENTRE


def _municipality(city: str, lat: float, lon: float) -> dict[str, str] | None:
    """The ISTAT municipality with this name; the nearest one when several share it."""
    candidates = _by_name().get(_short(words(city)), [])
    if not candidates:
        return None
    row = min(candidates, key=lambda r: _centre_distance(r, lat, lon))
    return row if _centre_distance(row, lat, lon) <= MAX_KM_FROM_CENTRE else None


def _address(feature: Mapping[str, Any]) -> AddressOut | None:
    props = feature.get("properties") or {}
    lon, lat = feature["geometry"]["coordinates"]
    street = props.get("name") if props.get("type") == "street" else props.get("street")
    city = props.get("city")
    if not street or not city or len(street) > 200:
        return None
    town = _municipality(city, lat, lon)
    if town is None:
        return None
    cap = str(props.get("postcode") or "")
    number = props.get("housenumber")
    return AddressOut(
        street=street,
        house_number=number if number and len(number) <= 20 else None,
        # The map still has withdrawn codes, such as 41100 for Modena.
        postal_code=cap if cap in town["caps"].split() else None,
        municipality=MunicipalityOut(
            istat_code=town["istat_code"],
            name=town["name"],
            province=town["province"],
            cap=town["cap"],
        ),
        lat=lat,
        lon=lon,
    )


@dataclass(frozen=True)
class TypedAddress:
    """ "via Emilia 100, 41121 Modena" split into its parts."""

    street: str
    house_number: str | None = None
    towns: tuple[dict[str, str], ...] = ()  # several when municipalities share the name


def _split_town(query: str) -> tuple[str, tuple[dict[str, str], ...]]:
    """The street part and the municipalities named by the last words, if any."""
    tokens = [t for t in re.split(r"[\s,()]+", query) if t and not _CAP.fullmatch(t)]
    provinces = {row["province"].lower() for row in all_municipalities()}
    ends: list[tuple[int, str | None]] = [(len(tokens), None)]
    if len(tokens) > 3 and tokens[-1].lower() in provinces:
        ends.insert(0, (len(tokens) - 1, tokens[-1].upper()))
    for end, province in ends:
        # Longest name first; at least two words stay for the street ("via Roma" is a street).
        for start in range(max(2, end - 6), end):
            rows = _by_name().get(_short(words(" ".join(tokens[start:end]))), [])
            rows = [r for r in rows if province in (None, r["province"])]
            if rows:
                return " ".join(tokens[:start]), tuple(rows)
    return " ".join(tokens), ()


def parse(query: str) -> TypedAddress:
    street, towns = _split_town(query)
    match = _LAST_NUMBER.match(street)
    if match is None:
        return TypedAddress(street, None, towns)
    return TypedAddress(match["street"], re.sub(r"\s", "", match["number"]), towns)


def _is_about(typed: TypedAddress, address: AddressOut) -> bool:
    """Photon also finds shops and stops by name: keep only streets that look like the text."""
    wanted = [w for w in words(typed.street) if w not in _STREET_TYPES]
    names = words(address.street)
    if not wanted:  # "via del corso"
        return set(words(typed.street)) <= set(names)
    return any(
        n.startswith(w) or (len(w) > 3 and SequenceMatcher(None, w, n).ratio() >= 0.8)
        for w in wanted
        for n in names
    )


def _best_first(typed: TypedAddress, found: list[AddressOut]) -> list[AddressOut]:
    """Whole words before beginnings of words: "via Roma" is not first of all "Via Romania"."""
    wanted = set(words(typed.street))
    relevant = [a for a in found if _is_about(typed, a)]
    return sorted(relevant, key=lambda a: not wanted <= set(words(a.street)))


def _get(path: str, params: dict[str, Any]) -> list[AddressOut]:
    base_url = get_settings().geocoder_url.rstrip("/")
    if not base_url:
        raise GeocoderUnavailableError("no geocoder configured")
    try:
        response = httpx.get(f"{base_url}{path}", params=params, timeout=TIMEOUT_S)
        response.raise_for_status()
        features = response.json()["features"]
        found = [_address(feature) for feature in features]
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        # `from None`: the original message quotes the URL, so the address.
        raise GeocoderUnavailableError(type(exc).__name__) from None
    return [address for address in found if address is not None]


def _distinct(addresses: list[AddressOut]) -> list[AddressOut]:
    """OpenStreetMap splits a street into many pieces: keep the first of each address."""
    seen: dict[tuple[str, str | None, str], AddressOut] = {}
    for a in addresses:
        key = (a.street.lower(), a.house_number, a.municipality.istat_code)
        seen.setdefault(key, a)
    return list(seen.values())


def _search(text: str, **where: Any) -> list[AddressOut]:
    params = {"q": text, "lang": "it", "layer": ["house", "street"], "limit": 40}
    return _get("/api", params | where)


def _search_in(typed: TypedAddress, town: Mapping[str, str]) -> list[AddressOut]:
    """Search around one municipality and keep only what lies in it."""
    lat, lon = float(town["lat"]), float(town["lon"])
    around = {"bbox": f"{lon - 0.35},{lat - 0.25},{lon + 0.35},{lat + 0.25}"}
    # With the town's name exact matches come first; without it half-typed words match too.
    found = _search(f"{typed.street} {town['name']}", **around)
    found += _search(typed.street, lat=lat, lon=lon, **around)
    if typed.house_number:
        exact = _search(f"{typed.street} {typed.house_number} {town['name']}", **around)
        found = [a for a in exact if a.house_number] + found
    return [a for a in found if a.municipality.istat_code == town["istat_code"]]


def search_addresses(query: str) -> list[AddressOut]:
    """Streets that match a partly typed address, best first, with the house number typed.

    Photon alone mixes up the parts ("via Emilia 100, Modena" finds number 100 of other towns),
    so the municipality and the number are recognised here.
    """
    typed = parse(query)
    if len(typed.street) < 3:
        return []
    found = [a for town in typed.towns[:3] for a in _search_in(typed, town)]
    found = _best_first(typed, found)
    if not found:
        # No town typed yet, or words that only look like one ("via borgo San Lorenzo").
        match = _LAST_NUMBER.match(query)
        typed = TypedAddress(match["street"], match["number"]) if match else TypedAddress(query)
        found = _search(query, countrycode="IT")
        if typed.house_number:
            found += _search(typed.street, countrycode="IT")
        found = _best_first(typed, found)
    return _with_number(found, typed.house_number)[:MAX_RESULTS]


def _with_number(found: list[AddressOut], number: str | None) -> list[AddressOut]:
    """One entry per street. Its point is the house's when the map knows that number."""
    streets: dict[tuple[str, str], AddressOut] = {}
    for a in found:
        is_exact = (a.house_number or "").lower() == (number or "").lower()
        key = (a.street.lower(), a.municipality.istat_code)
        known = streets.get(key)
        if known is None or (is_exact and number and known.house_number is None):
            streets[key] = a if is_exact else a.model_copy(update={"house_number": None})
    return [
        a if a.house_number else a.model_copy(update={"house_number": number})
        for a in streets.values()
    ]


def nearby_addresses(lat: float, lon: float) -> list[AddressOut]:
    """Addresses around a position shared by the browser, nearest first."""
    if not (math.isfinite(lat) and math.isfinite(lon)):
        return []
    params = {
        "lat": lat,
        "lon": lon,
        "lang": "it",
        "layer": ["house", "street"],
        "radius": NEARBY_RADIUS_KM,
        "limit": 10,
    }
    return _distinct(_get("/reverse", params))[:3]

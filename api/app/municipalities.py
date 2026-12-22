"""Italian municipalities: loading the full list and searching it from the forms.

Load or refresh the list (safe to repeat, keeps every other table):

    uv run python -m app.municipalities
"""

import csv
import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from functools import lru_cache
from pathlib import Path

from sqlalchemy import case, func, literal, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db import get_engine
from app.models import Municipality

MUNICIPALITIES_CSV = Path(__file__).resolve().parent / "data" / "municipalities.csv"

# Accented letters in Italian, German, French and Slovene official names.
_ACCENTED = "àáâäçčèéêëìíîïòóôöšùúûüžÈŠ"
_PLAIN = "aaaacceeeeiiiioooosuuuuzes"


@lru_cache
def all_municipalities() -> tuple[dict[str, str], ...]:
    with MUNICIPALITIES_CSV.open(encoding="utf-8", newline="") as handle:
        return tuple(csv.DictReader(handle))


def codes_for_cap(prefix: str) -> list[str]:
    """ISTAT codes with a postal code starting with `prefix`.

    The table keeps one postal code per municipality, but cities have many (Bologna: 40121-40141).
    """
    return [
        row["istat_code"]
        for row in all_municipalities()
        if any(cap.startswith(prefix) for cap in row["caps"].split())
    ]


def upsert_municipalities(session: Session, rows: Iterable[Mapping[str, str]]) -> None:
    values = [
        {
            "istat_code": row["istat_code"],
            "name": row["name"],
            "province": row["province"],
            "region": row["region"],
            "cap": row["cap"],
            "lat": float(row["lat"]),
            "lon": float(row["lon"]),
        }
        for row in rows
    ]
    stmt = insert(Municipality)
    updated = {
        c.name: stmt.excluded[c.name] for c in Municipality.__table__.columns if not c.primary_key
    }
    session.execute(
        stmt.on_conflict_do_update(index_elements=[Municipality.istat_code], set_=updated), values
    )


def _words(text: str) -> list[str]:
    """Lowercase words without accents or punctuation: "Forlì" -> ["forli"]."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.findall(r"[a-z0-9]+", plain.replace("ß", "ss"))


def search_municipalities(session: Session, query: str, limit: int) -> Sequence[Municipality]:
    """Best matches first: the exact name, names that start with the query, then the others.

    Every word of the query must start a word of the name, so "Reggio Emilia" finds
    "Reggio nell'Emilia". A query made of digits is a postal code.
    """
    words = _words(query)
    if not words:
        return []
    if len(words) == 1 and words[0].isdigit():
        stmt = select(Municipality).where(Municipality.istat_code.in_(codes_for_cap(words[0])))
        return session.scalars(stmt.order_by(Municipality.name).limit(limit)).all()

    lowered = func.replace(func.lower(Municipality.name), "ß", "ss")
    plain = func.translate(lowered, _ACCENTED, _PLAIN)
    name = literal(" ").concat(func.regexp_replace(plain, "[^a-z0-9]+", " ", "g"))
    phrase = " " + " ".join(words)
    stmt = select(Municipality).order_by(
        case((name == phrase, 0), (name.startswith(phrase), 1), else_=2), Municipality.name
    )
    # `words` holds only letters and digits: no LIKE wildcard to escape.
    for word in words:
        stmt = stmt.where(name.contains(f" {word}"))
    return session.scalars(stmt.limit(limit)).all()


def main() -> None:
    rows = all_municipalities()
    with Session(get_engine()) as session, session.begin():
        upsert_municipalities(session, rows)
    print(f"loaded {len(rows)} municipalities")


if __name__ == "__main__":
    main()

"""From the words of a caller to one answer. Plain rules, no AI: None means "not understood".

Every answer is repeated to the caller before it is kept, so a rule may be generous with the way
people speak, but never guesses between two answers.
"""

import difflib
import re
from datetime import date, time, timedelta
from functools import lru_cache

from app.models.enums import AvailabilityType, FunctionalNeed, Relationship
from app.municipalities import all_municipalities, words

WEEKDAYS = ("lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica")
MONTHS = (
    *("gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto"),
    *("settembre", "ottobre", "novembre", "dicembre"),
)
_DAY_WORDS = {words(name)[0]: number for number, name in enumerate(WEEKDAYS, start=1)}

_UNITS = (
    *("zero", "uno", "due", "tre", "quattro", "cinque", "sei", "sette", "otto", "nove", "dieci"),
    *("undici", "dodici", "tredici", "quattordici", "quindici", "sedici", "diciassette"),
    *("diciotto", "diciannove"),
)
_TENS = ("venti", "trenta", "quaranta", "cinquanta", "sessanta", "settanta", "ottanta", "novanta")


def _spell(number: int) -> str:
    if number < 20:
        return _UNITS[number]
    if number < 100:
        ten, unit = _TENS[number // 10 - 2], number % 10
        if unit == 0:
            return ten
        return (ten[:-1] if unit in (1, 8) else ten) + _UNITS[unit]
    if number < 1000:
        head = "" if number // 100 == 1 else _UNITS[number // 100]
        return head + "cento" + (_spell(number % 100) if number % 100 else "")
    head = "mille" if number // 1000 == 1 else _UNITS[number // 1000] + "mila"
    return head + (_spell(number % 1000) if number % 1000 else "")


_NUMBERS = {_spell(number): number for number in range(2100)} | {"primo": 1, "un": 1, "una": 1}


# Speech recognition doubles letters or not as it likes: "milenovecento", "otobre".
_AS_HEARD = {re.sub(r"(.)\1", r"\1", word): number for word, number in _NUMBERS.items()}


def _number(word: str) -> int | None:
    return _NUMBERS.get(word, _AS_HEARD.get(re.sub(r"(.)\1", r"\1", word)))


def _values(tokens: list[str]) -> list[int | str]:
    """Number words become numbers, also when said in pieces: "mille novecento quarantadue"."""
    result: list[int | str] = []
    at = 0
    while at < len(tokens):
        for length in range(min(4, len(tokens) - at), 0, -1):
            joined = "".join(tokens[at : at + length])
            if (number := _number(joined)) is not None:
                result.append(number)
                at += length
                break
        else:
            token = tokens[at]
            result.append(int(token) if token.isdecimal() and len(token) < 16 else token)
            at += 1
    return result


def _numbers(text: str) -> list[int]:
    return [value for value in _values(words(text)) if isinstance(value, int)]


def _has(text: str, *phrases: str) -> bool:
    """Whole words only: "ore" is not in "signore"."""
    plain = f" {' '.join(words(text))} "
    return any(f" {phrase} " in plain for phrase in phrases)


def wants_a_person(text: str) -> bool:
    return _has(text, "operatore", "operatrice", "operatori") or _has(
        text, "parlare con qualcuno", "parlare con una persona"
    )


def yes_or_no(text: str) -> bool | None:
    yes = _has(text, "si", "certo", "certamente", "ok", "okay", "va bene", "confermo", "perfetto")
    agrees = _has(text, "esatto", "giusto", "corretto", "d accordo", "acconsento", "accetto")
    not_ = _has(text, "non", "nemmeno", "neanche")
    wrong = _has(text, "sbagliato", "errato")
    no = _has(text, "no") or wrong or not_
    if yes and _has(text, "ma"):
        return None  # "sì, ma è Carlo"
    if yes or (not_ and wrong and not _has(text, "no")):  # "non è sbagliato" is asked again
        return None if no else True
    if no:
        return False  # also "non è giusto"
    return True if agrees else None


UNCLEAR = "?"  # something was said: it is not silence

# One word on a phone line. "Esatto": "Desatto", "E' fatto". "Sbagliato": "Spaiato", "Spai ado".
_LIKE_EXACTLY = re.compile(r"(?:[ei]|de|di|ri|bi)?[aei]?[sf]att?o")
_LIKE_WRONG = re.compile(r"(?:no|e)*s[bp]\w*a[td][oa]")


def settled_yes_or_no(text: str, yes: float, no: float) -> str:
    """The words written down, checked with how the sound leans: `yes` and `no` are the logarithms
    of the probability that the answer starts that way.

    The two mistakes are not alike. A false no costs a repetition, a false yes confirms something
    wrong: a "sì" counts only if the sound agrees. In doubt it is `UNCLEAR`, and asked again."""
    written, glued = yes_or_no(text), "".join(words(text))
    if written is None and _LIKE_WRONG.fullmatch(glued):
        return "no"
    if written is None and _LIKE_EXACTLY.fullmatch(glued):
        return "esatto" if yes > no else UNCLEAR
    if written is None and no > -1 and no - yes > 2:
        return "no"
    if written:
        sure = yes > -2 and yes - no > 1 if _has(text, "si") else yes - no > -1
        return text if sure else UNCLEAR
    return text


_BEFORE_A_NAME = {"mi", "si", "chiamo", "chiama", "sono", "e", "il", "mio", "suo", "nome", "io"}


def person_name(text: str) -> str | None:
    """Short answers only: a long sentence is not a name, unless it says "mi chiamo Anna"."""
    if said := re.search(r"\b(?:mi chiamo|si chiama)\s+([^.,;!?]+)", text, re.IGNORECASE):
        text = said[1]
    found = re.findall(r"[^\W\d_]+(?:['\u2019][^\W\d_]+)?", text)
    while found and words(found[0])[:1] and words(found[0])[0] in _BEFORE_A_NAME:
        found.pop(0)
    if not 1 <= len(found) <= 3 or yes_or_no(" ".join(found)) is not None:
        return None
    return " ".join(part[0].upper() + part[1:].lower() for part in found)[:80]


_RELATIONSHIPS: tuple[tuple[Relationship, tuple[str, ...]], ...] = (
    (Relationship.SOCIAL_WORKER, ("assistente sociale", "assistenti sociali")),
    (
        Relationship.CHILD,
        ("madre", "mamma", "padre", "papa", "babbo", "genitore", "genitori"),
    ),
    (Relationship.SPOUSE, ("marito", "moglie", "compagno", "compagna", "coniuge")),
    (
        Relationship.RELATIVE,
        (
            *("nonna", "nonno", "nonni", "zia", "zio", "sorella", "fratello", "suocera"),
            *("suocero", "cugina", "cugino", "figlio", "figlia", "parente", "cognata", "cognato"),
        ),
    ),
    (Relationship.FRIEND, ("amica", "amico", "vicina", "vicino")),
    (Relationship.SELF, ("me", "me stesso", "me stessa")),
)


def relationship(text: str) -> Relationship | None:
    """What the caller is to the person: whoever says "my mother" is a child."""
    found = {kind for kind, phrases in _RELATIONSHIPS if _has(text, *phrases)}
    if len(found) > 1:
        found.discard(Relationship.SELF)  # "per me e mia moglie" is asked again, "a me serve" not
    return found.pop() if len(found) == 1 else None


def birth_year(text: str, today: date) -> int | None:
    """ "1942", "millenovecentoquarantadue", "diciannove quarantadue", "del quarantadue"."""
    found = _numbers(re.sub(r"(\d)\.(\d{3})", r"\1\2", text))  # "1.940"
    if len(found) == 2 and found[0] == 19 and found[1] < 100:
        found = [1900 + found[1]]
    if len(found) == 2 and found[0] in range(20, 100, 10) and 0 < found[1] < 10:
        found = [sum(found)]  # "quaranta e cinque"
    if len(found) == 2 and found[0] in range(1900, 2010, 10) and 0 < found[1] < 10:
        found = [sum(found)]  # "millenovecentoquaranta, 5"
    if len(found) != 1:
        return None
    if _has(text, "anni"):  # an age: the year is right within one, the operator asks again
        found = [today.year - found[0]]
    elif 10 <= found[0] < 100:
        found = [1900 + found[0]]
    elif 900 <= found[0] < 1000:  # "novecentoquaranta", or the first word was lost
        found = [1000 + found[0]]
    return found[0] if 1900 <= found[0] <= 2010 else None


@lru_cache
def _places() -> dict[tuple[str, ...], list[dict[str, str]]]:
    places: dict[tuple[str, ...], list[dict[str, str]]] = {}
    for row in all_municipalities():
        for name in {row["name"], *row["name"].split("/")}:
            places.setdefault(tuple(words(name)), []).append(row)
    return places


_BEFORE_A_PLACE = {
    *("a", "ad", "in", "e", "il", "comune", "di", "nel", "abita", "vive", "abitiamo", "abito"),
    *("sta", "citta", "provincia", "vicino", "paese", "siamo", "si", "trova", "della"),
}


def municipality(text: str) -> dict[str, str] | None:
    """The row of the ISTAT list. Two places with one name are not told apart: None."""
    said = [token for token in words(text) if not token.isdecimal()]
    while said and said[0] in _BEFORE_A_PLACE and tuple(said) not in _places():
        said.pop(0)
    if not said:
        return None
    places = _places()
    # The whole answer, or its longest part that is a name: "Bologna in via Mazzini".
    for length in range(len(said), 0, -1):
        found = {
            row["istat_code"]: row
            for at in range(len(said) - length + 1)
            for row in places.get(tuple(said[at : at + length]), [])
            if length == len(said) or len("".join(said[at : at + length])) > 3
        }
        if found:
            return next(iter(found.values())) if len(found) == 1 else None
    # "Reggio Emilia" for "Reggio nell'Emilia".
    if len(said) > 1:
        inside = [
            rows[0] for name, rows in places.items() if set(said) <= set(name) and len(rows) == 1
        ]
        if len({row["istat_code"] for row in inside}) == 1:
            return inside[0]
    # One or two letters heard wrong. Only when a single name is close.
    joined = {" ".join(name): rows for name, rows in places.items() if len(rows) == 1}
    close = difflib.get_close_matches(" ".join(said), joined, n=2, cutoff=0.88)
    return joined[close[0]][0] if len(close) == 1 else None


_NEEDS: tuple[tuple[FunctionalNeed, tuple[str, ...]], ...] = (
    (
        FunctionalNeed.PERSONAL_HYGIENE,
        ("lavarsi", "lavarla", "lavarlo", "igiene", "bagno", "doccia", "pulizia personale"),
    ),
    (FunctionalNeed.DRESSING, ("vestirsi", "vestirla", "vestirlo", "vestiti")),
    (
        FunctionalNeed.TRANSFERS,
        ("alzarsi", "alzarla", "alzarlo", "sollevarla", "sollevarlo", "letto", "carrozzina"),
    ),
    (FunctionalNeed.WALKING_SUPPORT, ("camminare", "cammina", "muoversi", "deambulare")),
    (FunctionalNeed.FEEDING, ("mangiare", "imboccarla", "imboccarlo")),
    (
        FunctionalNeed.MEDICATION_REMINDERS,
        ("medicine", "medicinali", "farmaci", "pastiglie", "pillole", "terapia"),
    ),
    (FunctionalNeed.NIGHT_SUPERVISION, ("di notte", "la notte", "notturna")),
    (
        FunctionalNeed.COGNITIVE_SUPPORT,
        ("memoria", "dimentica", "confusa", "confuso", "disorientata", "disorientato"),
    ),
    (FunctionalNeed.HOUSEHOLD, ("pulire", "pulizie", "casa", "faccende", "lavatrice", "stirare")),
    (FunctionalNeed.COOKING, ("cucinare", "cucina", "pranzo", "cena", "pasti")),
    (FunctionalNeed.SHOPPING_ERRANDS, ("spesa", "commissioni")),
    (
        FunctionalNeed.ACCOMPANIMENT,
        ("accompagnarla", "accompagnarlo", "accompagnare", "visite", "medico", "uscire"),
    ),
    (FunctionalNeed.COMPANIONSHIP, ("compagnia", "sola", "solo", "parlare")),
)
NEED_NAMES = {
    FunctionalNeed.PERSONAL_HYGIENE: "igiene personale",
    FunctionalNeed.DRESSING: "vestirsi",
    FunctionalNeed.TRANSFERS: "alzarsi dal letto o dalla sedia",
    FunctionalNeed.WALKING_SUPPORT: "camminare",
    FunctionalNeed.FEEDING: "mangiare",
    FunctionalNeed.MEDICATION_REMINDERS: "ricordare le medicine",
    FunctionalNeed.NIGHT_SUPERVISION: "sorveglianza di notte",
    FunctionalNeed.COGNITIVE_SUPPORT: "memoria e orientamento",
    FunctionalNeed.HOUSEHOLD: "lavori di casa",
    FunctionalNeed.COOKING: "cucinare",
    FunctionalNeed.SHOPPING_ERRANDS: "spesa e commissioni",
    FunctionalNeed.ACCOMPANIMENT: "accompagnamento alle visite",
    FunctionalNeed.COMPANIONSHIP: "compagnia",
}


def needs(text: str) -> list[FunctionalNeed] | None:
    if _has(text, "tutto", "di tutto"):
        return None  # everything is not an answer an operator can use: the question is repeated
    return [need for need, phrases in _NEEDS if _has(text, *phrases)] or None


def care_type(text: str) -> AvailabilityType | None:
    if _has(
        text,
        *("convivenza", "convivente", "giorno e notte", "24 ore", "ventiquattro ore", "sempre"),
        *("vivere con", "viva con", "vive con", "abiti con", "dormire e vivere"),
        *("vivere in casa", "viva in casa", "vive in casa", "vivendo in casa", "abiti in casa"),
    ):
        return AvailabilityType.LIVE_IN
    found = {
        kind
        for kind, phrases in (
            (AvailabilityType.NIGHT, ("notte", "notti", "notturna")),
            (AvailabilityType.HOURLY, ("ora", "ore", "a ore", "mattina", "pomeriggio")),
            (AvailabilityType.DAY, ("giorno", "giornata", "di giorno")),
        )
        if _has(text, *phrases)
    }
    if found == {AvailabilityType.HOURLY, AvailabilityType.DAY}:
        return AvailabilityType.HOURLY  # "qualche ora al giorno"
    return found.pop() if len(found) == 1 else None


def _day(word: str) -> int | None:
    """Also glued to the word before, as it is often written down: "dall'unedì", "dallunedì"."""
    return next((n for day, n in _DAY_WORDS.items() if word == day or word.endswith(day[1:])), None)


def weekdays(text: str) -> list[int] | None:
    spoken = words(text)
    except_at = next((i for i, w in enumerate(spoken) if w in ("tranne", "escluso", "meno")), None)
    if except_at is not None:
        kept = weekdays(" ".join(spoken[:except_at]))
        dropped = weekdays(" ".join(spoken[except_at + 1 :]))
        if kept is None or dropped is None:
            return None
        return [day for day in kept if day not in dropped] or None
    if _has(text, "tutti i giorni", "tutti giorni", "ogni giorno", "tutta la settimana", "sempre"):
        return list(range(1, 8))
    named = [day for word in spoken if (day := _day(word))]
    ranged = re.search(r"(\w+) (?:al|a|alla) (\w+)", " ".join(spoken))
    if ranged and len(named) == 2 and _day(ranged[1]) and _day(ranged[2]):
        first, last = named
        return [day for day in range(1, 8) if first <= day <= last] if first <= last else None
    if _has(text, "fine settimana", "weekend", "week end"):
        named += [6, 7]
    if _has(text, "feriali", "giorni lavorativi", "in settimana"):
        named += [1, 2, 3, 4, 5]
    return sorted(set(named)) or None


def clock_time(text: str) -> time | None:
    """One time: "alle nove", "9:30", "tre e mezza del pomeriggio", "mezzogiorno"."""
    if _has(text, "mezzogiorno"):
        return time(12, 30) if _has(text, "mezza", "mezzo") else time(12)
    if _has(text, "mezzanotte"):
        return time(0, 30) if _has(text, "mezza", "mezzo") else time(0)
    found = _numbers(re.sub(r"\bun quarto\b", "quindici", text.lower()))
    if _has(text, "mezza", "mezzo"):
        found.append(30)
    if _has(text, "tre quarti") and found[-1:] == [3]:
        found[-1] = 45
    if not 1 <= len(found) <= 2:
        return None
    hour, minute = found[0], found[1] if len(found) == 2 else 0
    if _has(text, "meno"):
        hour, minute = hour - 1, 60 - minute
    if 1 <= hour < 12 and _has(text, "pomeriggio", "sera"):
        hour += 12
    return time(hour % 24, minute) if 0 <= hour <= 24 and 0 <= minute < 60 else None


def start_date(text: str, today: date) -> date | None:
    """The next day with that name or number. Never in the past."""
    if _has(text, "dopodomani"):
        return today + timedelta(days=2)
    if _has(text, "domani"):
        return today + timedelta(days=1)
    if _has(text, "subito", "oggi", "prima possibile", "adesso"):
        return today
    found = _numbers(text)
    months = [i for i, name in enumerate(MONTHS, start=1) if _has(text, name)]
    if _has(text, "tra", "fra"):
        if len(found) != 1 or months or not 1 <= found[0] <= 60:
            return None
        days = 7 if _has(text, "settimana", "settimane") else 1
        if days == 1 and not _has(text, "giorno", "giorni"):
            return None
        return today + timedelta(days=days * found[0])
    if len(months) == 1 and found:
        year = found[1] if len(found) == 2 else today.year
        try:
            chosen = date(year, months[0], found[0])
            if len(found) == 1 and chosen < today:
                chosen = date(year + 1, months[0], found[0])
        except ValueError:
            return None
        return chosen if chosen >= today and len(found) <= 2 else None
    named = [day for word in words(text) if (day := _day(word))]
    if len(named) == 1 and not found and not months:
        return today + timedelta(days=(named[0] - today.isoweekday()) % 7 or 7)
    return None


def phone_number(text: str) -> str | None:
    """Digits, also in groups: "tre tre tre, dodici, trentaquattro"."""
    values = _values(words(text))
    digits = "".join(str(value) for value in values if isinstance(value, int))
    # int() above drops the zeros that a group starts with: take digits as they were heard.
    written = "".join(re.findall(r"\d", text))
    if written and len(written) >= len(digits):
        digits = written
    digits = digits.removeprefix("0039")
    if digits.startswith("39") and len(digits) > 10:
        digits = digits[2:]
    return f"+39{digits}" if 6 <= len(digits) <= 11 else None

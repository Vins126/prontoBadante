"""What the phone line understands, and what it asks again instead of guessing."""

from collections.abc import Callable
from datetime import date, time

import pytest

from app.models.enums import AvailabilityType as T
from app.models.enums import FunctionalNeed as N
from app.models.enums import Relationship as R
from app.phone import understand as u

TODAY = date(2026, 12, 23)  # a Wednesday


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Sì.", True),
        ("sì sì, certo", True),
        ("Va bene, d'accordo.", True),
        ("No.", False),
        ("no no, non è giusto", False),
        ("Non è giusto", False),
        ("No, è sbagliato", False),
        ("non è sbagliato", None),
        ("Esatto", True),
        ("Non lo so", False),
        ("sì, anzi no", None),
        ("Sì, ma si chiama Carla", None),
        ("Bologna", None),
        ("", None),
    ],
)
def test_yes_or_no(text: str, expected: bool | None) -> None:
    assert u.yes_or_no(text) is expected


# Written down and measured on invented calls: (words, how likely a yes, how likely a no).
@pytest.mark.parametrize(
    ("text", "yes", "no", "expected"),
    [
        ("Sì.", 0.0, -7.6, True),
        ("Sì, è giusto.", -0.6, -7.1, True),
        ("Va bene.", -5.7, -6.1, True),
        ("De fatto.", -5.0, -6.6, True),  # "esatto"
        ("No.", -7.0, 0.0, False),
        ("Spai ado.", -0.8, -5.9, False),  # "sbagliato"
        ("Lo.", -4.0, -0.4, False),  # "no"
        # Written "Sì", but the caller said "no" or something else.
        ("Sì.", -2.7, -4.2, None),
        ("Sì. Sì. Sì.", -2.4, -4.5, None),
        ("Sì, ma è viato.", -2.0, -5.8, None),
        ("Sietta.", -0.3, -6.2, None),
        ("È inesatto.", -4.0, -6.0, None),
        ("La squadra ha vinto due a zero.", -3.1, -3.6, None),
    ],
)
def test_a_yes_needs_the_sound_to_agree(
    text: str, yes: float, no: float, expected: bool | None
) -> None:
    settled = u.settled_yes_or_no(text, yes, no)
    assert settled  # something was said: never taken for silence
    assert u.yes_or_no(settled) is expected


def test_who_asks_for_a_person_instead_of_a_yes_is_heard() -> None:
    assert u.wants_a_person(u.settled_yes_or_no("Vorrei un operatore.", -6.0, -7.0))


@pytest.mark.parametrize(
    ("text", "expected"),
    [("Operatore!", True), ("vorrei parlare con una persona", True), ("una persona sola", False)],
)
def test_a_person_is_always_reachable(text: str, expected: bool) -> None:
    assert u.wants_a_person(text) is expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Mi chiamo Anna.", "Anna"),
        ("Restate con noi. Si chiama Maria.", "Maria"),
        ("maria teresa", "Maria Teresa"),
        ("D'Angelo", "D'angelo"),
        ("sì", None),
        ("mia madre ha bisogno di qualcuno che la aiuti", None),
        ("1942", None),
        ("", None),
    ],
)
def test_names(text: str, expected: str | None) -> None:
    assert u.person_name(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("per mia madre", R.CHILD),
        ("È per me", R.SELF),
        ("a me serve per mio marito", R.SPOUSE),
        ("sono l'assistente sociale", R.SOCIAL_WORKER),
        ("per mia suocera", R.RELATIVE),
        ("per mio papà e mia zia", None),
        ("buongiorno", None),
    ],
)
def test_relationship(text: str, expected: R | None) -> None:
    assert u.relationship(text) is expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1942", 1942),
        ("Nel 1942.", 1942),
        ("millenovecentoquarantadue", 1942),
        ("mille novecento quarantadue", 1942),
        ("diciannove quarantadue", 1942),
        ("Milenovecentotrentuno.", 1931),
        ("quaranta e cinque", 1945),
        ("Milenovecentoquaranta, 5.", 1945),
        ("1.931", 1931),
        ("del trentotto", 1938),
        ("ha 84 anni", 1942),
        ("ottantaquattro anni", 1942),
        ("nel 1850", None),
        ("il 3 maggio 1942", None),
        ("non lo so", None),
    ],
)
def test_birth_year(text: str, expected: int | None) -> None:
    assert u.birth_year(text, TODAY) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Bologna", "Bologna"),
        ("abita a Bologna.", "Bologna"),
        ("Bologna, in via Mazzini", "Bologna"),
        ("Reggio Emilia", "Reggio nell'Emilia"),
        ("Forlì", "Forlì"),
        ("Bollogna", "Bologna"),
        ("San Lazzaro di Savena", "San Lazzaro di Savena"),
        ("Topolinia", None),
        ("a", None),
        ("", None),
    ],
)
def test_municipality(text: str, expected: str | None) -> None:
    found = u.municipality(text)
    assert (found and found["name"]) == expected


def test_every_municipality_is_understood_by_its_own_name() -> None:
    rows = u.all_municipalities()
    names = [row["name"] for row in rows]
    wrong = [
        row["name"]
        for row in rows
        if names.count(row["name"]) == 1
        and (found := u.municipality(row["name"])) is not None
        and found["istat_code"] != row["istat_code"]
    ]
    assert wrong == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "lavarsi, vestirsi e prendere le medicine",
            [N.PERSONAL_HYGIENE, N.DRESSING, N.MEDICATION_REMINDERS],
        ),
        ("fa fatica a camminare", [N.WALKING_SUPPORT]),
        ("un po' di tutto", None),
        ("boh", None),
    ],
)
def test_needs(text: str, expected: list[N] | None) -> None:
    assert u.needs(text) == expected


def test_every_need_can_be_said_and_repeated() -> None:
    assert {need for need, _ in u._NEEDS} == set(N) == set(u.NEED_NAMES)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("in convivenza", T.LIVE_IN),
        ("vorrei una persona che viva in casa", T.LIVE_IN),
        ("giorno e notte", T.LIVE_IN),
        ("solo di notte", T.NIGHT),
        ("qualche ora al giorno", T.HOURLY),
        ("tutto il giorno", T.DAY),
        ("signore", None),
    ],
)
def test_care_type(text: str, expected: T | None) -> None:
    assert u.care_type(text) is expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("dal lunedì al venerdì", [1, 2, 3, 4, 5]),
        ("Dall'unedì al venerdì.", [1, 2, 3, 4, 5]),
        ("Lunedì, al venerdì", [1, 2, 3, 4, 5]),
        ("lunedì, mercoledì e venerdì", [1, 3, 5]),
        ("il lunedì e il venerdì", [1, 5]),
        ("tutti i giorni", [1, 2, 3, 4, 5, 6, 7]),
        ("tutti i giorni tranne la domenica", [1, 2, 3, 4, 5, 6]),
        ("nel fine settimana", [6, 7]),
        ("tutti i giorni tranne quando viene mia figlia", None),
        ("dal venerdì al lunedì", None),
        ("quando capita", None),
    ],
)
def test_weekdays(text: str, expected: list[int] | None) -> None:
    assert u.weekdays(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("alle nove", time(9)),
        ("alle 9:30", time(9, 30)),
        ("alle otto e mezza", time(8, 30)),
        ("alle otto e un quarto", time(8, 15)),
        ("alle otto e tre quarti", time(8, 45)),
        ("alle nove meno un quarto", time(8, 45)),
        ("alle tre del pomeriggio", time(15)),
        ("alle 18", time(18)),
        ("a mezzogiorno", time(12)),
        ("a mezzanotte", time(0)),
        ("dalle 9 alle 13 e 30", None),
        ("alle 27", None),
        ("presto", None),
    ],
)
def test_clock_time(text: str, expected: time | None) -> None:
    assert u.clock_time(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("subito", TODAY),
        ("da domani", date(2026, 12, 24)),
        ("dopodomani", date(2026, 12, 25)),
        ("da lunedì", date(2026, 12, 28)),
        ("mercoledì", date(2026, 12, 30)),
        ("dal 15 gennaio", date(2027, 1, 15)),
        ("dal primo febbraio 2027", date(2027, 2, 1)),
        ("tra due settimane", date(2027, 1, 6)),
        ("tra dieci giorni", date(2027, 1, 2)),
        ("il 31 febbraio", None),
        ("il 3 marzo 2020", None),
        ("il 5", None),
        ("quando si può", None),
    ],
)
def test_start_date(text: str, expected: date | None) -> None:
    assert u.start_date(text, TODAY) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("000 123 4567", "+390001234567"),
        ("+39 000 1234567", "+390001234567"),
        ("zero cinque uno, dodici, trentaquattro, cinquantasei", "+39051123456"),
        ("0039051123456", "+39051123456"),  # as the switchboard gives the caller's number
        ("0041441234567", None),  # abroad: asked instead of made Italian
        ("tre tre tre", None),
        ("non lo ricordo", None),
    ],
)
def test_phone_number(text: str, expected: str | None) -> None:
    assert u.phone_number(text) == expected


@pytest.mark.parametrize(
    "understand",
    [
        *(u.yes_or_no, u.person_name, u.relationship, u.municipality, u.needs, u.care_type),
        *(u.weekdays, u.clock_time, u.phone_number),
        lambda text: u.birth_year(text, TODAY),
        lambda text: u.start_date(text, TODAY),
    ],
)
@pytest.mark.parametrize("text", ["9" * 400, "١٩٤٢", "\x00", "a " * 500, "mille " * 50, "²"])
def test_strange_sounds_never_break_a_call(understand: Callable[[str], object], text: str) -> None:
    understand(text)

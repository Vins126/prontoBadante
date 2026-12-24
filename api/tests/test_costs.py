"""Indicative cost for the family, against worked examples (#113)."""

import ast
import itertools
from datetime import date, time, timedelta
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app import costs
from app.costs import estimate, pay_tables, table_for
from app.models.enums import AvailabilityType as Care
from app.schemas.costs import CostEstimateOut

DAY = date(2026, 12, 1)
WORKING = [1, 2, 3, 4, 5]


def _cost(care: Care, days: list[int], start: int | None, end: int | None) -> CostEstimateOut:
    found = estimate(care, days, time(start or 0), time(end or 0), DAY)
    assert found is not None
    return found


def test_official_figures_of_2026() -> None:
    """Copied again by hand from the table of the Ministry, 1 January 2026."""
    table = table_for(DAY, pay_tables())
    assert table is not None
    figures = table.model_dump(mode="json")
    assert figures["live_in_month"] == {"CS": "1193.84", "DS": "1474.73"}
    assert figures["hourly"] == {"CS": "8.30", "DS": "9.97"}
    assert figures["night_care_month"] == {"CS": "1372.91", "DS": "1695.99"}
    assert (figures["night_presence_month"], figures["board_and_lodging_day"]) == ("811.09", "6.66")
    # INPS circular 9/2026: total less the share of the worker.
    assert [b["employer_hour"] for b in figures["contributions"]["brackets"]] == [
        f"{total - worker:.2f}" for total, worker in ((1.70, 0.43), (1.92, 0.48), (2.34, 0.59))
    ]
    assert figures["contributions"]["over_24_hours"] == f"{1.24 - 0.31:.2f}"


def test_live_in_against_a_published_example() -> None:
    """Live-in, CS, 54 hours, 2026, by the year: pay 14,326.08, thirteenth 1,393.64, TFR 1,342.02,
    INPS 2,611.44, care fund 112.32, in all 19,785.50.

    https://www.investireoggi.it/quanto-costa-una-badante-convivente-se-la-assumo-a-gennaio-2027-stipendio-contributi-tfr-e-agevolazioni/
    """
    cs = _cost(Care.LIVE_IN, [1, 2, 3, 4, 5, 6], None, None).lines[0]
    year = {k: v * 12 for k, v in cs.model_dump(exclude={"label_it"}).items()}
    assert year == pytest.approx(
        {
            "pay": 14326.08,
            "thirteenth": 1393.64,
            "severance": 1342.02,
            "contributions": 2611.44 + 112.32,
            "total": 19785.50,
        },
        abs=0.1,  # twelve times half a cent
    )


@pytest.mark.parametrize(
    ("days", "until", "hours", "inps_week"),
    [(WORKING, 12, 20, 25.40), (WORKING, 14, 30, 27.90)],
)
def test_hourly_contributions_against_published_examples(days, until, hours, inps_week) -> None:
    """Employer share for a week of 20 and of 30 hours.

    https://www.money.it/costo-colf-badanti-2026-tabelle-nuovi-importi-stipendio-contributi
    """
    found = _cost(Care.HOURLY, days, 8, until)
    assert found.weekly_hours == hours
    care_fund = 0.04 * hours
    week = found.lines[0].contributions * 12 / 52
    assert week - care_fund == pytest.approx(inps_week, abs=0.01)


def test_hourly_by_hand() -> None:
    """20 hours a week at 8.30: 8,632 a year, a twelfth more for the thirteenth month."""
    cs, ds = _cost(Care.DAY, WORKING, 8, 12).lines
    assert (cs.pay, cs.thirteenth, cs.severance) == (719.33, 59.94, 57.72)
    assert cs.contributions == round(1.31 * 20 * 52 / 12, 2)
    # 9.97 with its thirteenth is 10.80 an hour: the second INPS bracket.
    assert ds.contributions == round(1.48 * 20 * 52 / 12, 2)


def test_nights_go_from_presence_to_care() -> None:
    six = [1, 2, 3, 4, 5, 6]
    found = _cost(Care.NIGHT, six, 22, 6)
    assert [line.pay for line in found.lines] == [811.09, 1372.91, 1695.99]
    assert found.low <= found.lines[0].total <= found.lines[2].total <= found.high
    half = _cost(Care.NIGHT, [1, 2, 3], 22, 6)
    assert half.lines[0].pay == pytest.approx(811.09 / 2, abs=0.01)
    # Before 21 it is work, and a "night" that ends at noon is paid by the hour.
    assert len(_cost(Care.NIGHT, six, 20, 6).lines) == 2
    assert _cost(Care.NIGHT, [1], 22, 12).weekly_hours == 14


def test_more_than_one_person_can_do() -> None:
    assert not _cost(Care.DAY, WORKING, 8, 16).too_much_for_one
    assert _cost(Care.DAY, WORKING, 8, 17).too_much_for_one
    assert _cost(Care.LIVE_IN, [1, 2, 3, 4, 5, 6, 7], None, None).too_much_for_one
    assert _cost(Care.NIGHT, [1, 2, 3, 4, 5, 6, 7], 22, 6).too_much_for_one


def test_an_expired_table_says_so_and_an_old_one_is_not_used() -> None:
    [table] = [t for t in pay_tables() if t.valid_from.year == 2026]
    only = [table]
    args = (Care.LIVE_IN, WORKING, None, None)
    last = estimate(*args, table.valid_to, only)
    after = estimate(*args, table.valid_to + timedelta(days=1), only)
    assert last and after and (last.expired, after.expired) == (False, True)
    assert after.valid_to == table.valid_to
    assert estimate(*args, table.valid_to + timedelta(days=367), only) is None
    assert estimate(*args, table.valid_from - timedelta(days=1), only) is None
    new = table.model_copy(update={"valid_from": date(2027, 1, 1), "valid_to": date(2027, 12, 31)})
    assert not estimate(*args, date(2027, 1, 1), [table, new]).expired  # type: ignore[union-attr]


def test_tables_do_not_overlap_and_have_a_source() -> None:
    tables = pay_tables()
    for before, after in itertools.pairwise(tables):
        assert before.valid_to < after.valid_from
    assert all(t.pay_source.startswith("https://") and t.contributions_source_it for t in tables)


@given(
    st.sampled_from(Care),
    st.sets(st.integers(1, 7), min_size=1),
    st.times(),
    st.times(),
)
def test_every_request_has_a_sensible_range(care, days, start, end) -> None:
    found = estimate(care, sorted(days), start, end, DAY)
    assert found is not None
    assert 0 <= found.low <= min(line.total for line in found.lines)
    assert max(line.total for line in found.lines) <= found.high
    for line in found.lines:
        parts = line.pay + line.thirteenth + line.severance + line.contributions
        assert line.total == pytest.approx(parts, abs=0.001)


def test_never_used_in_the_matching() -> None:
    app = Path(costs.__file__).parent
    files = [*(app / "matching").rglob("*.py"), *(app / "llm").rglob("*.py")]
    assert len(files) > 10
    for path in files:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else []
            if isinstance(node, ast.ImportFrom):
                names = [node.module or "", *(f"{node.module}.{a.name}" for a in node.names)]
            assert not {"app.costs", "app.schemas.costs"} & set(names), path

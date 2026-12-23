"""Indicative monthly cost for the family, from the official minimum pay (#113). No LLM.

It informs, it never chooses: the matching must not import this module (a test checks it). The
figures are in `data/domestic_pay.json`, one entry per official table, with source and dates: a new
year is a new entry, old ones stay.
"""

import json
from collections.abc import Sequence
from datetime import date, datetime, time, timedelta
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Decimal
from functools import lru_cache
from pathlib import Path
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field

from app.models import CareRequest
from app.models.enums import AvailabilityType, CcnlLevel
from app.schemas.costs import CostEstimateOut, CostLineOut

ROME = ZoneInfo("Europe/Rome")
DATA = Path(__file__).parent / "data" / "domestic_pay.json"

WEEKS, MONTHS = 52, 12
LIVE_IN_HOURS = 54
MAX_HOURS = 40  # a week, for who does not live in
FULL_NIGHTS = 6  # a week: the monthly pay of the nights covers them, one night of rest
NIGHT_CARE_HOURS, NIGHT_PRESENCE_HOURS = 8, 5  # conventional hours, for the contributions
SEVERANCE_DIVISOR = Decimal("13.5")
TOO_OLD = timedelta(days=366)  # older tables say nothing useful any more

Money = Annotated[Decimal, Field(ge=0, decimal_places=2)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Bracket(_Strict):
    pay_up_to: Money | None
    employer_hour: Money


class Contributions(_Strict):
    over_24_hours: Money
    brackets: list[Bracket]
    care_fund_hour: Money


class PayTable(_Strict):
    valid_from: date
    valid_to: date
    pay_source: str
    pay_source_it: str
    contributions_source_it: str
    live_in_month: dict[CcnlLevel, Money]
    function_allowance_month: dict[CcnlLevel, Money]
    hourly: dict[CcnlLevel, Money]
    night_care_month: dict[CcnlLevel, Money]
    night_presence_month: Money
    board_and_lodging_day: Money
    contributions: Contributions


@lru_cache
def pay_tables() -> tuple[PayTable, ...]:
    """Every table, oldest first."""
    rows = json.loads(DATA.read_text(encoding="utf-8"))
    return tuple(sorted((PayTable(**row) for row in rows), key=lambda t: t.valid_from))


def table_for(day: date, tables: Sequence[PayTable]) -> PayTable | None:
    """The table of that day, or the last one before it when nobody has added the new one yet."""
    started = [t for t in tables if t.valid_from <= day]
    if not started or day - started[-1].valid_to > TOO_OLD:
        return None
    return started[-1]


def _hours(start: time, end: time) -> Decimal:
    minutes = (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute)
    return Decimal(minutes if minutes > 0 else minutes + 24 * 60) / 60


def _within_night(start: time, end: time, opens: time) -> bool:
    return end <= time(8) and (start >= opens or start < end)


def _line(
    label_it: str,
    table: PayTable,
    pay: Decimal,
    weekly_hours: Decimal,
    in_kind: Decimal = Decimal(0),
) -> CostLineOut:
    """The cost of a month, with what matures in it. `in_kind`: board and lodging, not paid in cash
    but part of the thirteenth month and of the severance pay."""
    thirteenth = (pay + in_kind) / MONTHS
    severance = (pay + in_kind + thirteenth) / SEVERANCE_DIVISOR
    hours = weekly_hours * WEEKS / MONTHS
    rates = table.contributions
    if weekly_hours > 24:
        rate = rates.over_24_hours
    else:
        effective = (pay + in_kind + thirteenth) / hours
        rate = next(
            b.employer_hour
            for b in rates.brackets
            if b.pay_up_to is None or effective <= b.pay_up_to
        )
    contributions = (rate + rates.care_fund_hour) * hours
    cents = [
        amount.quantize(Decimal("0.01"), ROUND_HALF_UP)
        for amount in (pay, thirteenth, severance, contributions)
    ]
    return CostLineOut(
        label_it=label_it,
        pay=float(cents[0]),
        thirteenth=float(cents[1]),
        severance=float(cents[2]),
        contributions=float(cents[3]),
        total=float(sum(cents)),
    )


def estimate_for(request: CareRequest) -> CostEstimateOut | None:
    """With the pay of the first day of work, or of today when it already started."""
    return estimate(
        request.care_type,
        request.weekdays,
        request.start_time,
        request.end_time,
        max(request.start_date, datetime.now(ROME).date()),
    )


LEVEL_IT = {
    CcnlLevel.CS: "Livello CS, senza diploma specifico",
    CcnlLevel.DS: "Livello DS, con formazione specifica",
}

LEAVES_OUT_IT = [
    "scatti di anzianità, premi e accordi sopra il minimo",
    "straordinari, festivi lavorati e sostituzioni durante ferie e riposi",
    "contributi più alti per i contratti a termine",
    "eventuali costi di chi prepara le buste paga",
    "detrazioni fiscali e aiuti pubblici, che possono abbassare il costo",
]


def estimate(
    care_type: AvailabilityType,
    weekdays: Sequence[int],
    start: time | None,
    end: time | None,
    on: date,
    tables: Sequence[PayTable] | None = None,
) -> CostEstimateOut | None:
    """The cost with the minimum pay of that day. None when there is nothing to compute it with."""
    table = table_for(on, pay_tables() if tables is None else tables)
    if table is None or not weekdays:
        return None
    days = len(set(weekdays))
    lines: list[CostLineOut] = []
    leaves_out = list(LEAVES_OUT_IT)
    too_much = False
    hours: Decimal | None = None

    if care_type is AvailabilityType.LIVE_IN:
        in_kind = table.board_and_lodging_day * 30
        for level in CcnlLevel:
            pay = table.live_in_month[level] + table.function_allowance_month[level]
            lines.append(_line(LEVEL_IT[level], table, pay, Decimal(LIVE_IN_HOURS), in_kind))
        leaves_out.insert(0, "vitto e alloggio, che offri tu in casa")
        too_much = days > 6
    elif start is None or end is None:
        return None
    elif care_type is AvailabilityType.NIGHT and _within_night(start, end, time(20)):
        nights = min(days, FULL_NIGHTS)
        share = Decimal(nights) / FULL_NIGHTS
        too_much = days > FULL_NIGHTS
        if _within_night(start, end, time(21)):
            lines.append(
                _line(
                    "Solo presenza: la notte si dorme",
                    table,
                    table.night_presence_month * share,
                    Decimal(NIGHT_PRESENCE_HOURS * nights),
                )
            )
        for level in CcnlLevel:
            lines.append(
                _line(
                    f"Assistenza durante la notte. {LEVEL_IT[level]}",
                    table,
                    table.night_care_month[level] * share,
                    Decimal(NIGHT_CARE_HOURS * nights),
                )
            )
        leaves_out.insert(0, "cena, colazione e un posto per dormire, che offri tu")
    else:
        hours = _hours(start, end) * days
        too_much = hours > MAX_HOURS
        for level in CcnlLevel:
            pay = table.hourly[level] * hours * WEEKS / MONTHS
            lines.append(_line(LEVEL_IT[level], table, pay, hours))

    totals = [Decimal(str(line.total)) for line in lines]
    return CostEstimateOut(
        low=int((min(totals) / 10).to_integral_value(ROUND_FLOOR) * 10),
        high=int((max(totals) / 10).to_integral_value(ROUND_CEILING) * 10),
        weekly_hours=float(hours) if hours is not None else None,
        too_much_for_one=too_much,
        lines=lines,
        leaves_out_it=leaves_out,
        valid_from=table.valid_from,
        valid_to=table.valid_to,
        expired=on > table.valid_to,
        source=table.pay_source,
        source_it=f"{table.pay_source_it}. {table.contributions_source_it}.",
    )

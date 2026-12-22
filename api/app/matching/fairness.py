"""Who gets proposed: an offline check by gender and age band (#103).

    uv run python -m app.matching.fairness            # prints the report
    uv run python -m app.matching.fairness --write    # updates docs/fairness.md

It ranks the caregivers for the 30 synthetic requests with the recorded model answers: no LLM is
called and nothing is saved. Like `record.py` it wipes and fills `<database>_recording`.
Gender and age are read here only, after the ranking, to count: they never reach the model, and
gender enters the score only when the family states a preference for intimate care.
"""

import argparse
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import API_DIR
from app.db import get_engine
from app.llm import LlmClient
from app.llm.calllog import MemoryCallLogger
from app.llm.replay import ReplayClient
from app.matching.pipeline import decide, weighted_percent
from app.matching.prompts import extract
from app.matching.record import use_recording_database
from app.matching.service import active_weights, judge_pool, load_pool
from app.models import Caregiver, CareRequest, Match
from app.models.enums import Gender, LlmPurpose
from app.synthetic.generate import _municipalities, generate
from app.synthetic.load import load_all

REPORT = API_DIR.parent / "docs" / "fairness.md"
RECORDINGS = API_DIR / "tests" / "llm_recordings"
RECORDED_ON = date(2026, 12, 16)  # MATCHING_TODAY of the recordings
SMALL_GROUP = 30
AGE_BANDS = ((40, "39 and under"), (50, "40-49"), (60, "50-59"), (200, "60 and over"))


@dataclass(frozen=True)
class Observation:
    """One caregiver judged for one request."""

    gender: Gender
    age: int
    percent: float
    proposed: bool
    gender_preference: bool  # the family stated one for intimate care


@dataclass(frozen=True)
class GroupRate:
    name: str
    judged: int
    proposed: int
    average_percent: float

    @property
    def rate(self) -> float:
        return self.proposed / self.judged


def age_band(age: int) -> str:
    return next(label for limit, label in AGE_BANDS if age < limit)


def rates(
    observations: Iterable[Observation], key: Callable[[Observation], str]
) -> list[GroupRate]:
    groups: dict[str, list[Observation]] = {}
    for o in observations:
        groups.setdefault(key(o), []).append(o)
    return [
        GroupRate(
            name,
            judged=len(found),
            proposed=sum(o.proposed for o in found),
            average_percent=sum(o.percent for o in found) / len(found),
        )
        for name, found in sorted(groups.items())
    ]


def observe(session: Session, client: LlmClient, *, today: date) -> list[Observation]:
    """Rank the pool of every request as a real run does, without saving a match."""
    version, _ = active_weights(session)
    caregivers = {c.id: c for c in session.scalars(select(Caregiver))}
    found = []
    for request in session.scalars(
        select(CareRequest).order_by(CareRequest.created_at, CareRequest.id)
    ).all():
        # Never added to the session: it only carries the request and the weights.
        pool = load_pool(session, Match(request_id=request.id, weights_version=version), today)
        needs = client.complete_json(
            extract.build(pool.form, pool.free_text),
            extract.ExtractedNeeds,
            purpose=LlmPurpose.EXTRACT,
        )
        judged = judge_pool(client, pool, needs.model_dump())
        top = {c.caregiver_id for c in decide(judged, pool.weights)}
        for c in judged:
            person = caregivers[c.caregiver_id]
            born = person.birth_date
            found.append(
                Observation(
                    gender=person.gender,
                    age=today.year
                    - born.year
                    - ((today.month, today.day) < (born.month, born.day)),
                    percent=weighted_percent(c.scores, pool.weights),
                    proposed=c.caregiver_id in top,
                    gender_preference=request.intimate_care_gender_preference is not None,
                )
            )
    return found


def _table(title: str, groups: list[GroupRate]) -> str:
    best = max((g.rate for g in groups if g.judged >= SMALL_GROUP), default=0)
    rows = [
        f"### {title}",
        "",
        "| Group | Times judged | Times proposed | Selection rate | Ratio to the highest | "
        "Average percentage |",
        "|---|---|---|---|---|---|",
    ]
    for g in groups:
        ratio = f"{g.rate / best:.2f}" if best else "-"
        if g.judged < SMALL_GROUP:
            ratio += " (few cases)"
        rows.append(
            f"| {g.name} | {g.judged} | {g.proposed} | {g.rate:.0%} | {ratio} | "
            f"{g.average_percent:.1f} |"
        )
    return "\n".join(rows)


def report(observations: list[Observation]) -> str:
    """The tables only: the text around them in docs/fairness.md is written by people."""
    free = [o for o in observations if not o.gender_preference]
    asked = [o for o in observations if o.gender_preference]
    return "\n\n".join(
        [
            _table("Gender, no preference stated", rates(free, lambda o: o.gender.value)),
            _table(
                "Gender, the family stated a preference for intimate care",
                rates(asked, lambda o: o.gender.value),
            ),
            _table("Age, all requests", rates(observations, lambda o: age_band(o.age))),
        ]
    )


BEGIN, END = "<!-- fairness:begin -->", "<!-- fairness:end -->"


def write_report(path: Path, tables: str) -> None:
    text = path.read_text(encoding="utf-8")
    before, rest = text.split(BEGIN, 1)
    _, after = rest.split(END, 1)
    path.write_text(f"{before}{BEGIN}\n\n{tables}\n\n{END}{after}", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="update docs/fairness.md")
    args = parser.parse_args()
    use_recording_database()
    load_all(generate(42, 200, 30), _municipalities(), now=datetime.now(UTC))
    client = ReplayClient(RECORDINGS, logger=MemoryCallLogger())
    with Session(get_engine()) as session:
        tables = report(observe(session, client, today=RECORDED_ON))
    print(tables)
    if args.write:
        write_report(REPORT, tables)


if __name__ == "__main__":
    main()

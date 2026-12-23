"""Closest caregivers when none passes the hard filters, with every requirement not met.

Deterministic, no LLM: these caregivers were not judged, so they get differences and no
percentage. The hard filters stay hard: an alternative becomes a proposal only after the
request is edited (with the family's agreement) and the match runs again.
"""

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.addresses import caregiver_point, point_of
from app.matching.commitments import Commitment, commitments_of
from app.matching.criteria import TOP_K, HardFilter
from app.matching.declined import left_out
from app.matching.filters import (
    CaregiverFacts,
    Excluded,
    FilterResult,
    RequestFacts,
    Slot,
    apply_hard_filters,
    availability_gaps,
    required_skills,
    taken_by,
)
from app.matching.outcome import AVAILABILITY_TYPE_IT, format_weekdays_it
from app.models import Caregiver, CareRequest, Municipality
from app.models.enums import CaregiverStatus, Skill
from app.schemas.requests import AlternativeOut, DifferenceOut

# Beyond these limits a caregiver is not "close" to the request, and is not worth a call.
MAX_DIFFERENCES = 3
MAX_DISTANCE_FACTOR = 2  # times the distance the caregiver accepts

_SKILL_IT: dict[Skill, str] = {
    Skill.DEMENTIA: "demenza e orientamento",
    Skill.MOBILITY: "mobilità e trasferimenti",
    Skill.SUPERVISION: "sorveglianza",
}


# Never among the alternatives: only the answer to "why not her?" says it.
_STATUS_IT: dict[CaregiverStatus, str] = {
    CaregiverStatus.ACTIVE: "disponibile",
    CaregiverStatus.BUSY: "già impegnata, senza altre ore libere",
    CaregiverStatus.SUSPENDED: "sospesa da un operatore",
    CaregiverStatus.CANDIDATE: "candidatura ancora da approvare",
    CaregiverStatus.REJECTED: "candidatura rifiutata",
}


@dataclass(frozen=True)
class AlternativesResult:
    matching_now: int
    alternatives: list[AlternativeOut]


def closest(excluded: Iterable[Excluded]) -> list[Excluded]:
    """Up to three: fewest differences, then no missing skill, then distance."""
    near = [
        e
        for e in excluded
        if HardFilter.STATUS_ACTIVE not in e.failed
        and len(e.failed) <= MAX_DIFFERENCES
        and e.distance_km <= e.caregiver.max_distance_km * MAX_DISTANCE_FACTOR
    ]
    near.sort(
        key=lambda e: (
            len(e.failed),
            HardFilter.CONDITION_SKILLS in e.failed,
            e.distance_km,
            e.caregiver.id,
        )
    )
    return near[:TOP_K]


def _join(texts: Iterable[str]) -> str:
    """Distinct texts in their order; a caregiver may have several availability windows."""
    return "; ".join(dict.fromkeys(texts)) or "nessuna disponibilità indicata"


def schedule_it(item: RequestFacts | Slot | Commitment) -> str:
    days = format_weekdays_it(sorted(item.weekdays))
    if item.start_time is None or item.end_time is None:
        return days
    return f"{days}, {item.start_time:%H:%M}-{item.end_time:%H:%M}"


def slot_period_it(slot: Slot) -> str:
    text = f"dal {slot.available_from:%d/%m/%Y}"
    if slot.available_until is not None:
        text += f" al {slot.available_until:%d/%m/%Y}"
    limits = []
    if slot.min_weeks is not None:
        limits.append(f"minimo {slot.min_weeks} settimane")
    if slot.max_weeks is not None:
        limits.append(f"massimo {slot.max_weeks} settimane")
    return ", ".join([text, *limits])


def skills_it(skills: Iterable[Skill]) -> str:
    return ", ".join(sorted(_SKILL_IT[s] for s in skills))


def differences(req: RequestFacts, item: Excluded) -> list[DifferenceOut]:
    cg = item.caregiver
    gaps = availability_gaps(req, cg.availabilities)

    def texts(failed: HardFilter) -> tuple[str, str]:
        slots: Sequence[Slot] = gaps.get(failed, ())
        match failed:
            case HardFilter.CARE_TYPE:
                return (
                    AVAILABILITY_TYPE_IT[req.care_type],
                    _join(AVAILABILITY_TYPE_IT[s.type] for s in slots),
                )
            case HardFilter.SCHEDULE_OVERLAP:
                offered = [schedule_it(s) for s in slots]
                offered += [f"già impegnata {schedule_it(c)}" for c in taken_by(req, cg)]
                return schedule_it(req), _join(offered)
            case HardFilter.PERIOD:
                end = f"al {req.end_date:%d/%m/%Y}" if req.end_date else "senza una fine"
                return f"dal {req.start_date:%d/%m/%Y} {end}", _join(map(slot_period_it, slots))
            case HardFilter.WITHIN_DISTANCE:
                return (
                    f"a {item.distance_km:.0f} km da lei",
                    f"si sposta fino a {cg.max_distance_km} km",
                )
            case HardFilter.PETS:
                return "animali in casa", "non lavora con animali in casa"
            case HardFilter.SMOKING:
                return "non fumatrice", "fuma"
            case HardFilter.DRIVER:
                missing = [
                    label
                    for has, label in ((cg.has_driving_license, "patente"), (cg.has_car, "auto"))
                    if not has
                ]
                return "patente e auto", "senza " + " e ".join(missing)
            case HardFilter.CONDITION_SKILLS:
                required = required_skills(req)
                return (
                    f"esperienza con {skills_it(required)}",
                    f"manca {skills_it(required - cg.skills)}",
                )
            case HardFilter.STATUS_ACTIVE:
                return "disponibile", _STATUS_IT[cg.status]

    result = []
    for failed in item.failed:
        requested, offered = texts(failed)
        result.append(
            DifferenceOut(
                filter=failed,
                requested_it=requested,
                offered_it=offered,
                health_related=failed is HardFilter.CONDITION_SKILLS,
            )
        )
    return result


class ActiveCaregivers:
    """Every active caregiver with her hours already taken, read once for one or more requests."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self.by_id = {
            c.id: c
            for c in session.scalars(
                select(Caregiver)
                .where(Caregiver.status == CaregiverStatus.ACTIVE)
                .options(
                    selectinload(Caregiver.skills),
                    selectinload(Caregiver.qualifications),
                    selectinload(Caregiver.availabilities),
                )
            )
        }
        self._taken = commitments_of(session, self.by_id.keys())
        self._towns = {m.istat_code: m for m in session.scalars(select(Municipality))}

    def compare(self, request: CareRequest) -> tuple[RequestFacts, FilterResult]:
        """The hard filters, without who the family declined or had before."""
        recipient, towns = request.care_recipient, self._towns
        req = RequestFacts.from_model(
            request, *point_of(recipient, towns[recipient.municipality_code])
        )
        skipped = left_out(self._session, request.id)
        facts = [
            CaregiverFacts.from_model(
                c, *caregiver_point(c, recipient, towns), commitments=self._taken.get(c.id, ())
            )
            for c in self.by_id.values()
            if c.id not in skipped
        ]
        return req, apply_hard_filters(req, facts)


def find_alternatives(session: Session, request_id: uuid.UUID) -> AlternativesResult:
    """Compare the request, as it is now, with every active caregiver."""
    request = session.scalar(
        select(CareRequest)
        .where(CareRequest.id == request_id)
        .options(selectinload(CareRequest.care_recipient))
    )
    if request is None:
        raise LookupError(f"care request {request_id} not found")
    active = ActiveCaregivers(session)
    req, result = active.compare(request)
    alternatives = []
    for item in closest(result.excluded):
        cg = active.by_id[item.caregiver.id]
        alternatives.append(
            AlternativeOut(
                caregiver_id=cg.id,
                caregiver_display_name=f"{cg.first_name} {cg.last_name}",
                caregiver_first_name=cg.first_name,
                distance_km=round(item.distance_km, 1),
                differences=differences(req, item),
            )
        )
    return AlternativesResult(matching_now=len(result.kept), alternatives=alternatives)

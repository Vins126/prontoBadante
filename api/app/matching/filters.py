"""Hard filters (step 2): deterministic exclusion of caregivers who cannot take the request.

Every `HardFilter` in criteria.py is implemented here. The result keeps the distance of each
kept caregiver (used for the proximity score and tie-breaking) and, for each excluded one,
every filter it failed, so the operator UI can answer "why not X".

Inputs are small immutable "facts" objects instead of ORM rows: they carry the point
needed for the distance and nothing else personal (no names, no contacts). Build them
from ORM rows with `CaregiverFacts.from_model` and `RequestFacts.from_model`.
"""

import uuid
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, time

from app.matching.commitments import Commitment, minutes_window, overlaps
from app.matching.criteria import HardFilter
from app.matching.geo import haversine_km
from app.matching.scores import QualificationLike
from app.models.caregivers import Availability, Caregiver
from app.models.enums import AvailabilityType, CaregiverStatus, FunctionalNeed, Gender, Skill
from app.models.requests import CareRequest

# Functional needs that require a specific caregiver skill (filter `condition_skills`).
# A need missing from this table is a soft criterion (skills_fit), never an exclusion.
#
#   need                 -> required skill
#   cognitive_support    -> dementia      (disorientation, memory)
#   transfers            -> mobility      (bed/chair transfers, lifting)
#   night_supervision    -> supervision   (supervision, including at night)
CONDITION_SKILLS: Mapping[FunctionalNeed, Skill] = {
    FunctionalNeed.COGNITIVE_SUPPORT: Skill.DEMENTIA,
    FunctionalNeed.TRANSFERS: Skill.MOBILITY,
    FunctionalNeed.NIGHT_SUPERVISION: Skill.SUPERVISION,
}

MINUTES_PER_DAY = 24 * 60


@dataclass(frozen=True)
class Slot:
    """One availability window of a caregiver (mirrors the `availabilities` table)."""

    type: AvailabilityType
    weekdays: frozenset[int]  # ISO: 1=Mon .. 7=Sun
    available_from: date
    start_time: time | None = None  # null = any hour (e.g. live-in)
    end_time: time | None = None
    available_until: date | None = None  # null = open-ended
    min_weeks: int | None = None
    max_weeks: int | None = None

    @classmethod
    def from_model(cls, a: Availability) -> "Slot":
        return cls(
            type=a.type,
            weekdays=frozenset(a.weekdays),
            available_from=a.available_from,
            start_time=a.start_time,
            end_time=a.end_time,
            available_until=a.available_until,
            min_weeks=a.min_weeks,
            max_weeks=a.max_weeks,
        )


@dataclass(frozen=True)
class CaregiverFacts:
    id: uuid.UUID
    status: CaregiverStatus
    lat: float  # caregiver's address, or centroid of the municipality
    lon: float
    max_distance_km: int
    gender: Gender
    ok_with_pets: bool = True
    smoker: bool = False
    has_driving_license: bool = False
    has_car: bool = False
    skills: frozenset[Skill] = frozenset()
    availabilities: tuple[Slot, ...] = ()
    qualifications: tuple[QualificationLike, ...] = ()
    commitments: tuple[Commitment, ...] = ()  # hours already given to other families

    @classmethod
    def from_model(
        cls, c: Caregiver, lat: float, lon: float, commitments: tuple[Commitment, ...] = ()
    ) -> "CaregiverFacts":
        """`lat`/`lon`: see `app.addresses.point_of`."""
        return cls(
            id=c.id,
            status=c.status,
            lat=lat,
            lon=lon,
            max_distance_km=c.max_distance_km,
            gender=c.gender,
            ok_with_pets=c.ok_with_pets,
            smoker=c.smoker,
            has_driving_license=c.has_driving_license,
            has_car=c.has_car,
            skills=frozenset(s.skill for s in c.skills),
            availabilities=tuple(Slot.from_model(a) for a in c.availabilities),
            qualifications=tuple(c.qualifications),
            commitments=commitments,
        )


@dataclass(frozen=True)
class RequestFacts:
    lat: float  # care recipient's address, or centroid of the municipality
    lon: float
    care_type: AvailabilityType
    weekdays: frozenset[int]
    start_date: date
    start_time: time | None = None
    end_time: time | None = None
    end_date: date | None = None  # null = open-ended
    needs: frozenset[FunctionalNeed] = frozenset()
    pets_at_home: bool = False
    smoking_ok: bool = False
    needs_driver: bool = False
    intimate_care_gender_preference: Gender | None = None

    @classmethod
    def from_model(cls, r: CareRequest, lat: float, lon: float) -> "RequestFacts":
        """`lat`/`lon`: see `app.addresses.point_of`."""
        recipient = r.care_recipient
        return cls(
            lat=lat,
            lon=lon,
            care_type=r.care_type,
            weekdays=frozenset(r.weekdays),
            start_date=r.start_date,
            start_time=r.start_time,
            end_time=r.end_time,
            end_date=r.end_date,
            needs=frozenset(recipient.functional_needs),
            pets_at_home=recipient.pets_at_home,
            smoking_ok=recipient.smoking_ok,
            needs_driver=r.needs_driver,
            intimate_care_gender_preference=r.intimate_care_gender_preference,
        )


@dataclass(frozen=True)
class Kept:
    caregiver: CaregiverFacts
    distance_km: float


@dataclass(frozen=True)
class Excluded:
    caregiver: CaregiverFacts
    distance_km: float
    failed: tuple[HardFilter, ...]  # in `HardFilter` declaration order, never empty


@dataclass(frozen=True)
class FilterResult:
    """Both lists are sorted by distance, then caregiver id: independent of input order."""

    kept: list[Kept] = field(default_factory=list)
    excluded: list[Excluded] = field(default_factory=list)

    def reasons(self, caregiver_id: uuid.UUID) -> tuple[HardFilter, ...]:
        """Failed filters of one caregiver; empty if kept (or unknown)."""
        for e in self.excluded:
            if e.caregiver.id == caregiver_id:
                return e.failed
        return ()


# --- schedule and period helpers -------------------------------------------------------


def _hours_covered(req: RequestFacts, slot: Slot) -> bool:
    if req.start_time is None or req.end_time is None:
        return True  # no hours requested (e.g. live-in): weekdays decide
    if slot.start_time is None or slot.end_time is None:
        return True  # available at any hour
    rs, re = minutes_window(req.start_time, req.end_time)
    ss, se = minutes_window(slot.start_time, slot.end_time)
    # the requested window may also fall in the after-midnight part of an overnight slot
    return any(ss <= rs + shift and re + shift <= se for shift in (0, MINUTES_PER_DAY))


def _schedule_covered(req: RequestFacts, slot: Slot) -> bool:
    return req.weekdays <= slot.weekdays and _hours_covered(req, slot)


def _period_covered(req: RequestFacts, slot: Slot) -> bool:
    """Available from the first day to the last one; an open-ended request needs an
    open-ended availability. The duration must respect the slot's min/max weeks."""
    if slot.available_from > req.start_date:
        return False
    if slot.available_until is not None and (
        req.end_date is None or slot.available_until < req.end_date
    ):
        return False
    if req.end_date is None:  # open-ended: longer than any minimum, beyond any maximum
        return slot.max_weeks is None
    # Both days are included (as for available_until): 1-14 February is two weeks.
    weeks = ((req.end_date - req.start_date).days + 1) / 7
    if slot.min_weeks is not None and weeks < slot.min_weeks:
        return False
    return not (slot.max_weeks is not None and weeks > slot.max_weeks)


# Day and hourly differ only in length: a day slot can cover an hourly request and vice versa
# when weekdays and hours are covered (checked by the schedule filter on the same slot).
# Night and live-in stay separate. Decided with the project owner on 16/12.
_DAYTIME = frozenset({AvailabilityType.DAY, AvailabilityType.HOURLY})


def care_type_compatible(requested: AvailabilityType, offered: AvailabilityType) -> bool:
    return requested == offered or (requested in _DAYTIME and offered in _DAYTIME)


def availability_gaps(
    req: RequestFacts, slots: Iterable[Slot]
) -> dict[HardFilter, tuple[Slot, ...]]:
    """Failed availability filters, each with the slots that came closest to passing it.

    Care type, schedule and period must hold for the SAME slot. Checked as a funnel: schedule
    is checked on the slots of the right type, period on the slots that also cover the
    schedule. When a stage leaves no slot, the next stage is still evaluated on the previous
    pool, so the operator sees every independent reason.
    """
    gaps: dict[HardFilter, tuple[Slot, ...]] = {}
    pool = list(slots)
    stages: tuple[tuple[HardFilter, Callable[[Slot], bool]], ...] = (
        (HardFilter.CARE_TYPE, lambda s: care_type_compatible(req.care_type, s.type)),
        (HardFilter.SCHEDULE_OVERLAP, lambda s: _schedule_covered(req, s)),
        (HardFilter.PERIOD, lambda s: _period_covered(req, s)),
    )
    for hard_filter, ok in stages:
        passing = [s for s in pool if ok(s)]
        if passing:
            pool = passing
        else:
            gaps[hard_filter] = tuple(pool)
    return gaps


def taken_by(req: RequestFacts, cg: CaregiverFacts) -> tuple[Commitment, ...]:
    """Her commitments that meet the requested hours."""
    return tuple(c for c in cg.commitments if overlaps(req, c))


def required_skills(req: RequestFacts) -> frozenset[Skill]:
    return frozenset(CONDITION_SKILLS[n] for n in req.needs if n in CONDITION_SKILLS)


def _failures(req: RequestFacts, cg: CaregiverFacts, distance_km: float) -> set[HardFilter]:
    failed = set(availability_gaps(req, cg.availabilities))
    if taken_by(req, cg):
        failed.add(HardFilter.SCHEDULE_OVERLAP)
    if cg.status is not CaregiverStatus.ACTIVE:
        failed.add(HardFilter.STATUS_ACTIVE)
    if distance_km > cg.max_distance_km:
        failed.add(HardFilter.WITHIN_DISTANCE)
    if req.pets_at_home and not cg.ok_with_pets:
        failed.add(HardFilter.PETS)
    if cg.smoker and not req.smoking_ok:
        failed.add(HardFilter.SMOKING)
    if req.needs_driver and not (cg.has_driving_license and cg.has_car):
        failed.add(HardFilter.DRIVER)
    if not required_skills(req) <= cg.skills:
        failed.add(HardFilter.CONDITION_SKILLS)
    return failed


def apply_hard_filters(request: RequestFacts, caregivers: Iterable[CaregiverFacts]) -> FilterResult:
    """Split caregivers into kept (with distance) and excluded (with every failed filter)."""
    kept: list[Kept] = []
    excluded: list[Excluded] = []
    for cg in caregivers:
        distance = haversine_km(request.lat, request.lon, cg.lat, cg.lon)
        failed = _failures(request, cg, distance)
        if failed:
            ordered = tuple(f for f in HardFilter if f in failed)
            excluded.append(Excluded(caregiver=cg, distance_km=distance, failed=ordered))
        else:
            kept.append(Kept(caregiver=cg, distance_km=distance))
    kept.sort(key=lambda k: (k.distance_km, k.caregiver.id))
    excluded.sort(key=lambda e: (e.distance_km, e.caregiver.id))
    return FilterResult(kept=kept, excluded=excluded)

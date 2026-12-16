import uuid
from dataclasses import replace
from datetime import UTC, date, datetime, time
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.matching.criteria import HardFilter
from app.matching.filters import (
    CONDITION_SKILLS,
    CaregiverFacts,
    RequestFacts,
    Slot,
    apply_hard_filters,
    care_type_compatible,
)
from app.matching.geo import haversine_km
from app.models.caregivers import Availability, Caregiver, CaregiverSkill, Qualification
from app.models.enums import (
    AvailabilityType,
    CaregiverStatus,
    FunctionalNeed,
    Gender,
    QualificationType,
    Skill,
)
from app.models.requests import CareRecipient, CareRequest

BOLOGNA = (44.4949, 11.3426)
CASALECCHIO = (44.4754, 11.2752)  # ~6 km from Bologna
MODENA = (44.6471, 10.9252)  # ~37 km from Bologna
START = date(2027, 1, 11)

WEEKDAYS = frozenset({1, 2, 3, 4, 5})


def slot(**kw: Any) -> Slot:
    base: dict[str, Any] = {
        "type": AvailabilityType.DAY,
        "weekdays": frozenset(range(1, 8)),
        "available_from": date(2027, 1, 1),
        "start_time": time(7),
        "end_time": time(15),
    }
    return Slot(**(base | kw))


def caregiver(**kw: Any) -> CaregiverFacts:
    base: dict[str, Any] = {
        "id": uuid.uuid4(),
        "status": CaregiverStatus.ACTIVE,
        "lat": CASALECCHIO[0],
        "lon": CASALECCHIO[1],
        "max_distance_km": 20,
        "gender": Gender.FEMALE,
        "ok_with_pets": True,
        "smoker": False,
        "has_driving_license": True,
        "has_car": True,
        "skills": frozenset({Skill.DEMENTIA, Skill.MOBILITY, Skill.SUPERVISION}),
        "availabilities": (slot(),),
    }
    return CaregiverFacts(**(base | kw))


def request(**kw: Any) -> RequestFacts:
    base: dict[str, Any] = {
        "lat": BOLOGNA[0],
        "lon": BOLOGNA[1],
        "care_type": AvailabilityType.DAY,
        "weekdays": WEEKDAYS,
        "start_date": START,
        "start_time": time(8),
        "end_time": time(13),
        "end_date": date(2027, 3, 8),
        "needs": frozenset({FunctionalNeed.COOKING}),
        "pets_at_home": False,
        "smoking_ok": False,
        "needs_driver": False,
    }
    return RequestFacts(**(base | kw))


def reasons(req: RequestFacts, cg: CaregiverFacts) -> tuple[HardFilter, ...]:
    result = apply_hard_filters(req, [cg])
    if result.kept:
        assert not result.excluded
        return ()
    (excluded,) = result.excluded
    assert excluded.caregiver is cg
    return excluded.failed


def test_baseline_caregiver_is_kept_with_distance() -> None:
    cg = caregiver()
    result = apply_hard_filters(request(), [cg])
    (kept,) = result.kept
    assert kept.caregiver is cg
    assert kept.distance_km == pytest.approx(haversine_km(*BOLOGNA, *CASALECCHIO))
    assert result.excluded == []
    assert result.reasons(cg.id) == ()


# One positive (kept) and one negative (excluded for exactly that filter) case per filter:
# (request overrides, caregiver overrides) for each side.
FILTER_CASES: dict[HardFilter, tuple[tuple[dict, dict], tuple[dict, dict]]] = {
    HardFilter.STATUS_ACTIVE: (
        ({}, {"status": CaregiverStatus.ACTIVE}),
        ({}, {"status": CaregiverStatus.CANDIDATE}),
    ),
    HardFilter.WITHIN_DISTANCE: (
        ({}, {"lat": MODENA[0], "lon": MODENA[1], "max_distance_km": 50}),
        ({}, {"lat": MODENA[0], "lon": MODENA[1], "max_distance_km": 30}),
    ),
    HardFilter.CARE_TYPE: (
        (
            {"care_type": AvailabilityType.HOURLY},
            {"availabilities": (slot(type=AvailabilityType.HOURLY),)},
        ),
        (
            {"care_type": AvailabilityType.HOURLY},
            {"availabilities": (slot(type=AvailabilityType.NIGHT),)},
        ),
    ),
    HardFilter.SCHEDULE_OVERLAP: (
        ({}, {"availabilities": (slot(weekdays=WEEKDAYS, start_time=time(8)),)}),
        ({}, {"availabilities": (slot(weekdays=frozenset({1, 2, 3})),)}),
    ),
    HardFilter.PERIOD: (
        ({}, {"availabilities": (slot(available_from=START),)}),
        ({}, {"availabilities": (slot(available_from=date(2027, 2, 1)),)}),
    ),
    HardFilter.PETS: (
        ({"pets_at_home": True}, {"ok_with_pets": True}),
        ({"pets_at_home": True}, {"ok_with_pets": False}),
    ),
    HardFilter.SMOKING: (
        ({"smoking_ok": True}, {"smoker": True}),
        ({"smoking_ok": False}, {"smoker": True}),
    ),
    HardFilter.DRIVER: (
        ({"needs_driver": True}, {"has_driving_license": True, "has_car": True}),
        ({"needs_driver": True}, {"has_driving_license": True, "has_car": False}),
    ),
    HardFilter.CONDITION_SKILLS: (
        (
            {"needs": frozenset({FunctionalNeed.COGNITIVE_SUPPORT})},
            {"skills": frozenset({Skill.DEMENTIA})},
        ),
        (
            {"needs": frozenset({FunctionalNeed.COGNITIVE_SUPPORT})},
            {"skills": frozenset({Skill.MOBILITY, Skill.SUPERVISION})},
        ),
    ),
}


def test_every_hard_filter_has_cases() -> None:
    assert set(FILTER_CASES) == set(HardFilter)


@pytest.mark.parametrize("hard_filter", list(HardFilter))
def test_filter_positive(hard_filter: HardFilter) -> None:
    (req_kw, cg_kw), _ = FILTER_CASES[hard_filter]
    assert reasons(request(**req_kw), caregiver(**cg_kw)) == ()


@pytest.mark.parametrize("hard_filter", list(HardFilter))
def test_filter_negative(hard_filter: HardFilter) -> None:
    _, (req_kw, cg_kw) = FILTER_CASES[hard_filter]
    assert reasons(request(**req_kw), caregiver(**cg_kw)) == (hard_filter,)


def test_pets_at_home_and_not_ok_with_pets_is_excluded_for_pets() -> None:
    cg = caregiver(ok_with_pets=False)
    result = apply_hard_filters(request(pets_at_home=True), [cg])
    assert result.kept == []
    assert result.reasons(cg.id) == (HardFilter.PETS,)
    # no pets at home: the same caregiver is fine
    assert reasons(request(pets_at_home=False), cg) == ()


def test_smoking_ok_does_not_exclude_non_smokers() -> None:
    assert reasons(request(smoking_ok=True), caregiver(smoker=False)) == ()


@pytest.mark.parametrize("license_, car", [(False, False), (False, True), (True, False)], ids=str)
def test_driver_needs_both_license_and_car(license_: bool, car: bool) -> None:
    cg = caregiver(has_driving_license=license_, has_car=car)
    assert reasons(request(needs_driver=True), cg) == (HardFilter.DRIVER,)
    assert reasons(request(needs_driver=False), cg) == ()


@pytest.mark.parametrize(("need", "skill"), list(CONDITION_SKILLS.items()))
def test_condition_skill_table(need: FunctionalNeed, skill: Skill) -> None:
    req = request(needs=frozenset({need, FunctionalNeed.COMPANIONSHIP}))
    assert reasons(req, caregiver(skills=frozenset({skill}))) == ()
    others = frozenset(set(Skill) - {skill})
    assert reasons(req, caregiver(skills=others)) == (HardFilter.CONDITION_SKILLS,)


def test_condition_skill_table_is_documented_mapping() -> None:
    assert CONDITION_SKILLS == {
        FunctionalNeed.COGNITIVE_SUPPORT: Skill.DEMENTIA,
        FunctionalNeed.TRANSFERS: Skill.MOBILITY,
        FunctionalNeed.NIGHT_SUPERVISION: Skill.SUPERVISION,
    }


def test_needs_without_required_skill_never_exclude() -> None:
    unmapped = frozenset(set(FunctionalNeed) - set(CONDITION_SKILLS))
    assert reasons(request(needs=unmapped), caregiver(skills=frozenset())) == ()


def test_inactive_statuses_are_excluded() -> None:
    for status in set(CaregiverStatus) - {CaregiverStatus.ACTIVE}:
        assert reasons(request(), caregiver(status=status)) == (HardFilter.STATUS_ACTIVE,)


def test_distance_exactly_at_radius_is_kept() -> None:
    cg = caregiver(lat=BOLOGNA[0], lon=BOLOGNA[1], max_distance_km=0)
    assert reasons(request(), cg) == ()


# --- schedule ----------------------------------------------------------------------------


NIGHT = {"care_type": AvailabilityType.NIGHT, "start_time": time(21), "end_time": time(7)}


def night_slot(start: int, end: int) -> Slot:
    return slot(type=AvailabilityType.NIGHT, start_time=time(start), end_time=time(end))


def test_overnight_slot_covers_overnight_request() -> None:
    assert reasons(request(**NIGHT), caregiver(availabilities=(night_slot(20, 8),))) == ()


def test_overnight_slot_too_short_is_excluded() -> None:
    cg = caregiver(availabilities=(night_slot(22, 6),))
    assert reasons(request(**NIGHT), cg) == (HardFilter.SCHEDULE_OVERLAP,)


def test_request_after_midnight_inside_overnight_slot() -> None:
    req = request(care_type=AvailabilityType.NIGHT, start_time=time(1), end_time=time(5))
    assert reasons(req, caregiver(availabilities=(night_slot(21, 7),))) == ()


def test_daytime_slot_does_not_cover_overnight_request() -> None:
    req = request(care_type=AvailabilityType.DAY, start_time=time(21), end_time=time(7))
    cg = caregiver(availabilities=(slot(start_time=time(0), end_time=time(23)),))
    assert reasons(req, cg) == (HardFilter.SCHEDULE_OVERLAP,)


def test_hours_partly_outside_slot_are_excluded() -> None:
    cg = caregiver(availabilities=(slot(start_time=time(9), end_time=time(17)),))
    assert reasons(request(), cg) == (HardFilter.SCHEDULE_OVERLAP,)


def test_live_in_without_hours_checks_weekdays_only() -> None:
    req = request(
        care_type=AvailabilityType.LIVE_IN,
        weekdays=frozenset(range(1, 7)),
        start_time=None,
        end_time=None,
    )
    live_in = slot(type=AvailabilityType.LIVE_IN, start_time=None, end_time=None)
    assert reasons(req, caregiver(availabilities=(replace(live_in, weekdays=req.weekdays),))) == ()
    short_week = replace(live_in, weekdays=frozenset(range(1, 6)))
    assert reasons(req, caregiver(availabilities=(short_week,))) == (HardFilter.SCHEDULE_OVERLAP,)


def test_slot_without_hours_covers_any_hours() -> None:
    cg = caregiver(availabilities=(slot(start_time=None, end_time=None),))
    assert reasons(request(), cg) == ()


# --- period ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("req_kw", "slot_kw", "kept"),
    [
        ({"end_date": date(2027, 3, 8)}, {"available_until": date(2027, 3, 8)}, True),
        ({"end_date": date(2027, 3, 8)}, {"available_until": date(2027, 3, 7)}, False),
        ({"end_date": None}, {"available_until": date(2030, 1, 1)}, False),
        ({"end_date": None}, {"available_until": None}, True),
        (
            {"end_date": date(2027, 1, 24)},
            {"min_weeks": 2},
            True,
        ),  # 14 days, first and last included
        ({"end_date": date(2027, 1, 23)}, {"min_weeks": 2}, False),
        ({"end_date": None}, {"min_weeks": 12}, True),
        ({"end_date": date(2027, 3, 7)}, {"max_weeks": 8}, True),  # exactly 8 weeks
        ({"end_date": date(2027, 3, 8)}, {"max_weeks": 8}, False),
        ({"end_date": None}, {"max_weeks": 52}, False),
    ],
)
def test_period(req_kw: dict, slot_kw: dict, kept: bool) -> None:
    got = reasons(request(**req_kw), caregiver(availabilities=(slot(**slot_kw),)))
    assert got == (() if kept else (HardFilter.PERIOD,))


# --- availability must fit in ONE slot ---------------------------------------------------


def test_type_schedule_and_period_must_hold_in_the_same_slot() -> None:
    right_type_wrong_period = slot(available_from=date(2027, 6, 1))
    wrong_type_right_period = slot(type=AvailabilityType.NIGHT)
    cg = caregiver(availabilities=(right_type_wrong_period, wrong_type_right_period))
    assert reasons(request(), cg) == (HardFilter.PERIOD,)
    good = slot()
    assert reasons(request(), replace(cg, availabilities=(*cg.availabilities, good))) == ()


def test_wrong_type_still_reports_schedule_and_period() -> None:
    night_late = slot(
        type=AvailabilityType.NIGHT, weekdays=frozenset({6, 7}), available_from=date(2028, 1, 1)
    )
    assert reasons(request(), caregiver(availabilities=(night_late,))) == (
        HardFilter.CARE_TYPE,
        HardFilter.SCHEDULE_OVERLAP,
        HardFilter.PERIOD,
    )


def test_no_availability_fails_every_availability_filter() -> None:
    assert reasons(request(), caregiver(availabilities=())) == (
        HardFilter.CARE_TYPE,
        HardFilter.SCHEDULE_OVERLAP,
        HardFilter.PERIOD,
    )


def test_all_failed_filters_are_listed_in_declaration_order() -> None:
    cg = caregiver(
        status=CaregiverStatus.SUSPENDED,
        lat=MODENA[0],
        lon=MODENA[1],
        max_distance_km=5,
        ok_with_pets=False,
        smoker=True,
        has_car=False,
        skills=frozenset(),
        availabilities=(),
    )
    req = request(pets_at_home=True, needs_driver=True, needs=frozenset({FunctionalNeed.TRANSFERS}))
    result = apply_hard_filters(req, [cg])
    assert result.kept == []
    assert result.reasons(cg.id) == tuple(HardFilter)
    assert result.excluded[0].distance_km == pytest.approx(haversine_km(*BOLOGNA, *MODENA))


def test_results_are_sorted_by_distance_then_id() -> None:
    near, far = caregiver(), caregiver(lat=MODENA[0], lon=MODENA[1], max_distance_km=50)
    twin_a, twin_b = sorted([caregiver(), caregiver()], key=lambda c: c.id)
    result = apply_hard_filters(request(), [far, twin_b, near, twin_a])
    kept_ids = [k.caregiver.id for k in result.kept]
    assert kept_ids[-1] == far.id
    assert kept_ids.index(twin_a.id) < kept_ids.index(twin_b.id)


def test_reasons_of_unknown_caregiver_is_empty() -> None:
    assert apply_hard_filters(request(), []).reasons(uuid.uuid4()) == ()


# --- properties --------------------------------------------------------------------------

# Points around northern/central Italy: distances from 0 to a few hundred km.
lat = st.floats(min_value=43.0, max_value=46.0, allow_nan=False)
lon = st.floats(min_value=9.0, max_value=13.0, allow_nan=False)


@st.composite
def caregivers(draw: st.DrawFn) -> CaregiverFacts:
    return caregiver(
        id=uuid.UUID(int=draw(st.integers(0, 2**128 - 1))),
        lat=draw(lat),
        lon=draw(lon),
        max_distance_km=draw(st.integers(0, 300)),
        ok_with_pets=draw(st.booleans()),
        smoker=draw(st.booleans()),
        has_car=draw(st.booleans()),
        status=draw(st.sampled_from(CaregiverStatus)),
    )


@given(lat, lon, st.lists(caregivers(), max_size=20))
def test_no_caregiver_beyond_max_distance_is_ever_kept(
    req_lat: float, req_lon: float, cgs: list[CaregiverFacts]
) -> None:
    req = request(lat=req_lat, lon=req_lon)
    result = apply_hard_filters(req, cgs)
    assert len(result.kept) + len(result.excluded) == len(cgs)
    for k in result.kept:
        d = haversine_km(req_lat, req_lon, k.caregiver.lat, k.caregiver.lon)
        assert d <= k.caregiver.max_distance_km
        assert k.distance_km == d
    for e in result.excluded:
        beyond = e.distance_km > e.caregiver.max_distance_km
        assert (HardFilter.WITHIN_DISTANCE in e.failed) == beyond


@given(
    st.lists(caregivers(), max_size=12, unique_by=lambda c: c.id),
    st.booleans(),
    st.booleans(),
    st.randoms(use_true_random=False),
)
def test_filter_result_is_independent_of_input_order(
    cgs: list[CaregiverFacts], pets: bool, smoking_ok: bool, rnd: Any
) -> None:
    req = request(pets_at_home=pets, smoking_ok=smoking_ok)
    shuffled = list(cgs)
    rnd.shuffle(shuffled)
    assert apply_hard_filters(req, cgs) == apply_hard_filters(req, shuffled)


# --- adapters from ORM rows --------------------------------------------------------------


def test_facts_from_orm_models() -> None:
    cg_id = uuid.uuid4()
    qual = Qualification(
        type=QualificationType.OSS,
        issuer="Ente demo",
        issued_on=date(2020, 1, 1),
        verified_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    cg = Caregiver(
        id=cg_id,
        status=CaregiverStatus.ACTIVE,
        gender=Gender.MALE,
        max_distance_km=15,
        ok_with_pets=False,
        smoker=False,
        has_driving_license=True,
        has_car=False,
        skills=[CaregiverSkill(skill=Skill.DEMENTIA, years_experience=3)],
        qualifications=[qual],
        availabilities=[
            Availability(
                type=AvailabilityType.NIGHT,
                weekdays=[1, 2, 3],
                start_time=time(21),
                end_time=time(7),
                available_from=date(2027, 1, 1),
                available_until=None,
                min_weeks=4,
                max_weeks=None,
            )
        ],
    )
    facts = CaregiverFacts.from_model(cg, lat=CASALECCHIO[0], lon=CASALECCHIO[1])
    assert facts == CaregiverFacts(
        id=cg_id,
        status=CaregiverStatus.ACTIVE,
        lat=CASALECCHIO[0],
        lon=CASALECCHIO[1],
        max_distance_km=15,
        gender=Gender.MALE,
        ok_with_pets=False,
        smoker=False,
        has_driving_license=True,
        has_car=False,
        skills=frozenset({Skill.DEMENTIA}),
        availabilities=(
            Slot(
                type=AvailabilityType.NIGHT,
                weekdays=frozenset({1, 2, 3}),
                start_time=time(21),
                end_time=time(7),
                available_from=date(2027, 1, 1),
                min_weeks=4,
            ),
        ),
        qualifications=(qual,),
    )

    recipient = CareRecipient(
        functional_needs=[FunctionalNeed.TRANSFERS], pets_at_home=True, smoking_ok=False
    )
    req = CareRequest(
        care_type=AvailabilityType.NIGHT,
        weekdays=[1, 2],
        start_time=time(22),
        end_time=time(6),
        start_date=START,
        end_date=None,
        needs_driver=False,
        intimate_care_gender_preference=Gender.FEMALE,
        care_recipient=recipient,
    )
    req_facts = RequestFacts.from_model(req, lat=BOLOGNA[0], lon=BOLOGNA[1])
    assert req_facts == RequestFacts(
        lat=BOLOGNA[0],
        lon=BOLOGNA[1],
        care_type=AvailabilityType.NIGHT,
        weekdays=frozenset({1, 2}),
        start_date=START,
        start_time=time(22),
        end_time=time(6),
        end_date=None,
        needs=frozenset({FunctionalNeed.TRANSFERS}),
        pets_at_home=True,
        smoking_ok=False,
        needs_driver=False,
        intimate_care_gender_preference=Gender.FEMALE,
    )
    # transfers need without mobility skill, pets not ok
    assert reasons(req_facts, facts) == (HardFilter.PETS, HardFilter.CONDITION_SKILLS)


@pytest.mark.parametrize(
    ("requested", "offered", "compatible"),
    [
        (AvailabilityType.HOURLY, AvailabilityType.DAY, True),
        (AvailabilityType.DAY, AvailabilityType.HOURLY, True),
        (AvailabilityType.HOURLY, AvailabilityType.NIGHT, False),
        (AvailabilityType.DAY, AvailabilityType.LIVE_IN, False),
        (AvailabilityType.NIGHT, AvailabilityType.DAY, False),
        (AvailabilityType.LIVE_IN, AvailabilityType.DAY, False),
    ],
)
def test_day_and_hourly_are_interchangeable(requested, offered, compatible) -> None:
    assert care_type_compatible(requested, offered) is compatible


def test_day_slot_covers_an_hourly_request_only_inside_its_hours() -> None:
    day_8_to_18 = slot(type=AvailabilityType.DAY, start_time=time(8), end_time=time(18))
    cg = caregiver(availabilities=(day_8_to_18,))
    inside = request(care_type=AvailabilityType.HOURLY, start_time=time(9), end_time=time(12))
    outside = request(care_type=AvailabilityType.HOURLY, start_time=time(17), end_time=time(20))
    assert reasons(inside, cg) == ()
    assert reasons(outside, cg) == (HardFilter.SCHEDULE_OVERLAP,)

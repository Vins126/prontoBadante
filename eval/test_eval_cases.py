"""Case-set tests: schema validation, coverage, honesty of expectations, no PII.

These tests need no LLM and no database. The hard-filter helper below mirrors
the documented filters in ``app.matching.criteria`` (including the condition
skill mapping from spec D2) only to prove the expectations are reachable:
every ``must_include_top3`` caregiver must pass them, and in the empty-result
case every caregiver must fail at least one. The real filters live in lane D2.
"""

import csv
import math
import re
from datetime import time
from pathlib import Path

import pytest
import run_eval

from app.schemas.caregivers import CaregiverApplicationIn
from app.schemas.requests import CareRequestIn

CASES = run_eval.load_cases()
CASE_IDS = [case.id for case in CASES]

REQUIRED_COVERAGE = {
    "dementia_night",
    "live_in_pets",
    "language_mismatch",
    "diet_halal",
    "diet_diabetic",
    "religious_practices",
    "intimate_care_preference",
    "distance_edge",
    "empty_result",
    "prompt_injection",
    "contradictory_free_text",
}

CONDITION_SKILLS = {
    "cognitive_support": "dementia",
    "transfers": "mobility",
    "night_supervision": "supervision",
}


def _municipalities() -> dict[str, dict[str, str]]:
    with run_eval.MUNICIPALITIES_CSV.open(encoding="utf-8") as handle:
        return {row["istat_code"]: row for row in csv.DictReader(handle)}


def _distance_km(a: str, b: str) -> float:
    rows = _municipalities()
    lat1, lon1 = float(rows[a]["lat"]), float(rows[a]["lon"])
    lat2, lon2 = float(rows[b]["lat"]), float(rows[b]["lon"])
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    h = (
        math.sin(math.radians(lat2 - lat1) / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    )
    return 6371 * 2 * math.asin(math.sqrt(h))


def _minutes(value: time) -> int:
    return value.hour * 60 + value.minute


def _hours_cover(avail_start, avail_end, req_start, req_end) -> bool:
    if req_start is None or req_end is None:
        return True
    if avail_start is None or avail_end is None:
        return False
    a_start, a_end = _minutes(avail_start), _minutes(avail_end)
    r_start, r_end = _minutes(req_start), _minutes(req_end)
    if a_end <= a_start:
        a_end += 24 * 60
    if r_end <= r_start:
        r_end += 24 * 60
    return a_start <= r_start and a_end >= r_end


def hard_filter_failures(case: run_eval.EvalCase, caregiver: run_eval.EvalCaregiver) -> list[str]:
    req = case.request
    app = caregiver.application
    failures: list[str] = []

    distance = _distance_km(req.care_recipient.municipality_code, app.municipality_code)
    if distance > app.max_distance_km:
        failures.append("within_distance")
    if req.care_recipient.pets_at_home and not app.ok_with_pets:
        failures.append("pets")
    if app.smoker and not req.care_recipient.smoking_ok:
        failures.append("smoking")
    if req.needs_driver and not (app.has_driving_license and app.has_car):
        failures.append("driver")
    skills = {s.skill.value for s in app.skills}
    for need in req.care_recipient.functional_needs:
        required = CONDITION_SKILLS.get(need.value)
        if required and required not in skills:
            failures.append(f"condition_skills:{need.value}->{required}")

    def availability_ok(avail) -> bool:
        if avail.type is not req.care_type:
            return False
        if not set(req.schedule.weekdays) <= set(avail.schedule.weekdays):
            return False
        if not _hours_cover(
            avail.schedule.start_time,
            avail.schedule.end_time,
            req.schedule.start_time,
            req.schedule.end_time,
        ):
            return False
        if avail.period.start > req.period.start:
            return False
        if req.period.end is None:
            if avail.period.end is not None:
                return False
        elif avail.period.end is not None and avail.period.end < req.period.end:
            return False
        if req.period.end is not None:
            weeks = ((req.period.end - req.period.start).days + 1) / 7
            if avail.min_weeks is not None and weeks < avail.min_weeks:
                return False
            if avail.max_weeks is not None and weeks > avail.max_weeks:
                return False
        return True

    if not any(availability_ok(avail) for avail in app.availabilities):
        failures.append("care_type/schedule/period")
    return failures


def test_case_count_and_pool_sizes() -> None:
    assert 15 <= len(CASES) <= 20
    for case in CASES:
        assert 6 <= len(case.caregivers) <= 10, case.id


@pytest.mark.parametrize("case", CASES, ids=CASE_IDS)
def test_cases_validate_against_api_schemas(case: run_eval.EvalCase) -> None:
    # The loader already validated them; re-validate the dumped shapes so the
    # acceptance criterion is exercised directly against the API schemas.
    CareRequestIn.model_validate(case.request.model_dump(mode="json"))
    for caregiver in case.caregivers:
        CaregiverApplicationIn.model_validate(caregiver.application.model_dump(mode="json"))


def test_cases_cover_required_situations() -> None:
    covered = {tag for case in CASES for tag in case.covers}
    assert covered >= REQUIRED_COVERAGE, REQUIRED_COVERAGE - covered


@pytest.mark.parametrize("case", CASES, ids=CASE_IDS)
def test_expected_top3_pass_hard_filters(case: run_eval.EvalCase) -> None:
    for caregiver_id in case.expected.must_include_top3:
        failures = hard_filter_failures(case, case.caregiver(caregiver_id))
        assert failures == [], f"{case.id}/{caregiver_id} cannot be proposed: {failures}"


def test_empty_result_case_really_is_empty() -> None:
    empty = [case for case in CASES if case.expected.expect_empty]
    assert len(empty) == 1
    case = empty[0]
    assert case.expected.must_include_top3 == []
    assert set(case.expected.must_exclude) == {c.id for c in case.caregivers}
    for caregiver in case.caregivers:
        assert hard_filter_failures(case, caregiver), (
            f"{caregiver.id} passes every hard filter, so the result is not empty"
        )


@pytest.mark.parametrize("case", CASES, ids=CASE_IDS)
def test_no_real_personal_data(case: run_eval.EvalCase) -> None:
    requester = case.request.requester
    assert requester.email.endswith("@example.org")
    assert requester.last_name.startswith("Esempio")
    assert (requester.phone or "").startswith("+39 000")
    for caregiver in case.caregivers:
        app = caregiver.application
        assert app.email.endswith("@example.org"), caregiver.id
        assert app.phone.startswith("+39 000"), caregiver.id
        assert app.last_name.startswith("Esempio"), caregiver.id
        assert app.password == "demo-password-not-real", caregiver.id  # noqa: S105 demo


def test_no_forbidden_fields_in_case_files() -> None:
    pattern = re.compile(
        r"^\s*(nationality|religion|ethnicity|nazionalita|religione|etnia)\s*:",
        re.IGNORECASE | re.MULTILINE,
    )
    for path in sorted(run_eval.CASES_DIR.glob("*.yaml")):
        assert not pattern.search(path.read_text(encoding="utf-8")), path.name


def test_municipality_codes_exist_in_demo_dataset() -> None:
    known = set(_municipalities())
    for case in CASES:
        codes = {case.request.care_recipient.municipality_code} | {
            c.application.municipality_code for c in case.caregivers
        }
        assert codes <= known, f"{case.id}: unknown municipality codes {codes - known}"


def test_case_files_match_case_ids() -> None:
    files = {path.stem for path in Path(run_eval.CASES_DIR).glob("*.yaml")}
    assert files == set(CASE_IDS)

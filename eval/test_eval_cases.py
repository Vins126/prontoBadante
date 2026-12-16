"""Case-set tests: schema validation, coverage, honesty of expectations, no PII.

These tests need no LLM and no database. Expectations are checked with the real hard filters
(``app.matching.filters``): every ``must_include_top3`` caregiver must pass them, and in the
empty-result case every caregiver must fail at least one.
"""

import csv
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
import run_eval

from app.caregivers.service import caregiver_from_application
from app.families.service import request_from_form
from app.matching.filters import CaregiverFacts, RequestFacts, apply_hard_filters
from app.models.enums import CaregiverStatus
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


def _municipalities() -> dict[str, dict[str, str]]:
    with run_eval.MUNICIPALITIES_CSV.open(encoding="utf-8") as handle:
        return {row["istat_code"]: row for row in csv.DictReader(handle)}


def hard_filter_failures(case: run_eval.EvalCase, caregiver: run_eval.EvalCaregiver) -> list[str]:
    """The filters the caregiver fails according to the real decision model (lane D2)."""
    towns = _municipalities()

    def centroid(code: str) -> tuple[float, float]:
        return float(towns[code]["lat"]), float(towns[code]["lon"])

    request = request_from_form(case.request, datetime.now(UTC))
    row = caregiver_from_application(caregiver.application)
    row.id = uuid.uuid4()
    row.status = CaregiverStatus.ACTIVE  # the runner loads the pool as reviewed
    facts = CaregiverFacts.from_model(row, *centroid(row.municipality_code))
    result = apply_hard_filters(
        RequestFacts.from_model(request, *centroid(request.care_recipient.municipality_code)),
        [facts],
    )
    return [f.value for f in result.reasons(row.id)]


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

from dataclasses import dataclass
from datetime import UTC, date, datetime

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.matching.criteria import MAX_SCORE, MIN_SCORE
from app.matching.scores import (
    STRONG_QUALIFICATIONS,
    intimate_care_score,
    proximity_score,
    qualifications_score,
)
from app.models.caregivers import Qualification
from app.models.enums import Gender, QualificationType

TODAY = date(2027, 1, 11)
VERIFIED = datetime(2026, 6, 1, tzinfo=UTC)


@dataclass(frozen=True)
class Q:
    type: QualificationType
    expires_on: date | None = None
    verified_at: datetime | None = VERIFIED


# --- proximity ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("distance", "max_km", "expected"),
    [
        (0, 20, 5),
        (4, 20, 5),
        (4.01, 20, 4),
        (8, 20, 4),
        (12, 20, 3),
        (16, 20, 2),
        (16.5, 20, 1),
        (20, 20, 1),
        (35, 20, 1),  # beyond the radius (cannot pass the filters, but stays in range)
        (0, 0, 5),
        (0.1, 0, 1),
    ],
)
def test_proximity_bands(distance: float, max_km: float, expected: int) -> None:
    assert proximity_score(distance, max_km) == expected


@pytest.mark.parametrize("distance", [-1.0, float("nan"), float("inf")])
def test_proximity_rejects_invalid_distance(distance: float) -> None:
    with pytest.raises(ValueError, match="invalid distance"):
        proximity_score(distance, 20)


@given(
    st.floats(min_value=0, max_value=500, allow_nan=False),
    st.floats(min_value=0, max_value=500, allow_nan=False),
    st.integers(min_value=0, max_value=300),
)
def test_proximity_in_range_and_never_better_when_farther(
    d1: float, d2: float, max_km: int
) -> None:
    near, far = sorted((d1, d2))
    s_near, s_far = proximity_score(near, max_km), proximity_score(far, max_km)
    assert MIN_SCORE <= s_far <= s_near <= MAX_SCORE


# --- qualifications ----------------------------------------------------------------------


def test_no_qualifications_scores_one() -> None:
    assert qualifications_score([], on=TODAY) == 1


@pytest.mark.parametrize("qtype", sorted(STRONG_QUALIFICATIONS))
def test_strong_qualifications_weigh_more(qtype: QualificationType) -> None:
    assert qualifications_score([Q(qtype)], on=TODAY) == 3
    assert qualifications_score([Q(QualificationType.FIRST_AID)], on=TODAY) == 2


def test_strong_titles_are_uni_oss_and_regional_certificate() -> None:
    assert {
        QualificationType.UNI_11766,
        QualificationType.OSS,
        QualificationType.REGIONAL_FAMILY_ASSISTANT,
    } == STRONG_QUALIFICATIONS


@pytest.mark.parametrize(
    ("types", "expected"),
    [
        ([QualificationType.FIRST_AID], 2),
        ([QualificationType.MUNICIPAL_REGISTER, QualificationType.FIRST_AID], 3),
        ([QualificationType.OSS, QualificationType.FIRST_AID], 4),
        ([QualificationType.OSS, QualificationType.UNI_11766], 5),
        (list(QualificationType), 5),  # capped
    ],
)
def test_points_add_up_and_cap_at_five(types: list[QualificationType], expected: int) -> None:
    assert qualifications_score([Q(t) for t in types], on=TODAY) == expected


def test_duplicates_count_once() -> None:
    assert qualifications_score([Q(QualificationType.FIRST_AID)] * 4, on=TODAY) == 2


def test_unverified_qualifications_count_nothing() -> None:
    assert qualifications_score([Q(QualificationType.OSS, verified_at=None)], on=TODAY) == 1


def test_expired_qualifications_count_nothing() -> None:
    expired = Q(QualificationType.UNI_11766, expires_on=date(2027, 1, 10))
    expiring_today = Q(QualificationType.UNI_11766, expires_on=TODAY)
    assert qualifications_score([expired], on=TODAY) == 1
    assert qualifications_score([expiring_today], on=TODAY) == 3


def test_defaults_to_today() -> None:
    far_future = Q(QualificationType.OSS, expires_on=date(9999, 12, 31))
    long_expired = Q(QualificationType.UNI_11766, expires_on=date(2000, 1, 1))
    assert qualifications_score([far_future, long_expired]) == 3


def test_accepts_orm_qualifications() -> None:
    q = Qualification(
        type=QualificationType.OSS,
        issuer="Ente demo",
        issued_on=date(2020, 1, 1),
        expires_on=None,
        verified_at=VERIFIED,
    )
    assert qualifications_score([q], on=TODAY) == 3


@given(
    st.lists(
        st.builds(
            Q,
            type=st.sampled_from(QualificationType),
            expires_on=st.none() | st.dates(),
            verified_at=st.none() | st.just(VERIFIED),
        ),
        max_size=10,
    )
)
def test_qualifications_score_in_range(quals: list[Q]) -> None:
    assert MIN_SCORE <= qualifications_score(quals, on=TODAY) <= MAX_SCORE


# --- intimate care -----------------------------------------------------------------------


@pytest.mark.parametrize("gender", list(Gender))
def test_no_preference_is_neutral_for_everyone(gender: Gender) -> None:
    assert intimate_care_score(None, gender) == 3


@pytest.mark.parametrize("pref", list(Gender))
@pytest.mark.parametrize("gender", list(Gender))
def test_preference_met_or_not(pref: Gender, gender: Gender) -> None:
    score = intimate_care_score(pref, gender)
    assert score == (5 if pref == gender else 1)
    assert MIN_SCORE <= score <= MAX_SCORE  # a score, never an exclusion

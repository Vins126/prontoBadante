"""Code-scored soft criteria (see `CODE_SCORED` in criteria.py): no LLM involved.

Every function returns an integer score on the same 1-5 scale as the LLM rubric, so the
decision model can weight all criteria uniformly.
"""

import math
from collections.abc import Iterable
from datetime import date, datetime
from typing import Protocol

from app.matching.criteria import MAX_SCORE, MIN_SCORE
from app.models.enums import Gender, QualificationType


class QualificationLike(Protocol):
    """What the score needs from a qualification (the ORM `Qualification` fits)."""

    @property
    def type(self) -> QualificationType: ...

    @property
    def expires_on(self) -> date | None: ...

    @property
    def verified_at(self) -> datetime | None: ...


# Proximity: share of the caregiver's own radius used by the trip -> score.
# (upper bound of distance / max_km, score), checked in order.
PROXIMITY_BANDS: tuple[tuple[float, int], ...] = (
    (0.2, 5),
    (0.4, 4),
    (0.6, 3),
    (0.8, 2),
)

# Qualifications: the recognised training titles weigh more than registers and first aid.
STRONG_QUALIFICATIONS: frozenset[QualificationType] = frozenset(
    {
        QualificationType.UNI_11766,
        QualificationType.OSS,
        QualificationType.REGIONAL_FAMILY_ASSISTANT,  # attestato regionale
    }
)
STRONG_POINTS, WEAK_POINTS = 2, 1


def _clamp(score: int) -> int:
    return max(MIN_SCORE, min(MAX_SCORE, score))


def proximity_score(distance_km: float, max_km: float) -> int:
    """5 when the trip uses at most 20% of the caregiver's radius, then one point less per
    further 20%; 1 at (or beyond) 80% of the radius. A zero radius only allows distance 0."""
    if not math.isfinite(distance_km) or distance_km < 0:
        raise ValueError(f"invalid distance: {distance_km!r}")
    if max_km <= 0:
        return MAX_SCORE if distance_km == 0 else MIN_SCORE
    ratio = distance_km / max_km
    for upper, score in PROXIMITY_BANDS:
        if ratio <= upper:
            return score
    return MIN_SCORE


def is_valid_qualification(q: QualificationLike, on: date) -> bool:
    """Verified by an operator and not expired on `on` (no expiry date = never expires)."""
    return q.verified_at is not None and (q.expires_on is None or q.expires_on >= on)


def is_main_qualification(q: QualificationLike, on: date) -> bool:
    """A recognised training title, verified and not expired on `on`.

    What "certified" means here: a caregiver without one cannot become active (review.py).
    Registers and first aid alone are not enough.
    """
    return q.type in STRONG_QUALIFICATIONS and is_valid_qualification(q, on)


def qualifications_score(
    qualifications: Iterable[QualificationLike], on: date | None = None
) -> int:
    """1 + points of the distinct valid qualification types, capped at 5.

    UNI 11766, OSS and the regional family-assistant certificate are worth 2 points each;
    any other valid type (registers, first aid, other) is worth 1. Unverified or expired
    qualifications count nothing, and duplicates of the same type count once.
    Examples: none -> 1, first aid only -> 2, OSS -> 3, OSS + first aid -> 4, OSS + UNI -> 5.
    """
    today = on or date.today()
    types = {q.type for q in qualifications if is_valid_qualification(q, today)}
    points = sum(STRONG_POINTS if t in STRONG_QUALIFICATIONS else WEAK_POINTS for t in types)
    return _clamp(MIN_SCORE + points)


def intimate_care_score(pref: Gender | None, gender: Gender) -> int:
    """Soft preference only, never a filter: no preference -> 3 for everyone;
    preference met -> 5; not met -> 1 (the candidate stays in the ranking)."""
    if pref is None:
        return 3
    return MAX_SCORE if gender == pref else MIN_SCORE

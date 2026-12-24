"""Why a caregiver was not proposed for a request (#110). By code, on the data of today, no LLM.

The filters are the ones of a search (`apply_hard_filters`) and what differs is said with the words
of the alternatives. Whoever passes all of them was judged, or not, in the last search: its saved
scores say where she ended.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.addresses import caregiver_point, point_of
from app.matching.alternatives import differences, schedule_it, skills_it, slot_period_it
from app.matching.commitments import commitments_of
from app.matching.criteria import HardFilter, SoftCriterion
from app.matching.declined import declined_caregivers, replaced_caregivers
from app.matching.filters import (
    CaregiverFacts,
    Excluded,
    RequestFacts,
    apply_hard_filters,
    required_skills,
)
from app.matching.outcome import AVAILABILITY_TYPE_IT
from app.matching.pipeline import CriterionScore, ScoredCandidate, rank_all
from app.matching.service import weights_of
from app.models import Caregiver, CareRequest, Match, MatchScore, Municipality
from app.models.enums import MatchStatus
from app.schemas.requests import CheckOut, DifferenceOut, WhyNotOut, WhyNotReason


def _passed(req: RequestFacts, cg: CaregiverFacts, distance_km: float) -> dict[HardFilter, str]:
    """What she offers for each filter, when it is enough."""
    slots = cg.availabilities
    skills = required_skills(req) & cg.skills
    return {
        HardFilter.STATUS_ACTIVE: "disponibile",
        HardFilter.WITHIN_DISTANCE: f"si sposta fino a {cg.max_distance_km} km",
        HardFilter.CARE_TYPE: "; ".join(dict.fromkeys(AVAILABILITY_TYPE_IT[s.type] for s in slots)),
        HardFilter.SCHEDULE_OVERLAP: "; ".join(dict.fromkeys(schedule_it(s) for s in slots)),
        HardFilter.PERIOD: "; ".join(dict.fromkeys(slot_period_it(s) for s in slots)),
        HardFilter.PETS: "accetta animali" if cg.ok_with_pets else "non lavora con animali in casa",
        HardFilter.SMOKING: "fuma" if cg.smoker else "non fuma",
        HardFilter.DRIVER: "patente e auto"
        if cg.has_driving_license and cg.has_car
        else "non guida per lavoro",
        HardFilter.CONDITION_SKILLS: f"esperienza con {skills_it(skills)}" if skills else "-",
    }


def _requested(req: RequestFacts, distance_km: float) -> dict[HardFilter, str]:
    end = f"al {req.end_date:%d/%m/%Y}" if req.end_date else "senza una fine"
    needed = required_skills(req)
    return {
        HardFilter.STATUS_ACTIVE: "disponibile",
        HardFilter.WITHIN_DISTANCE: f"a {distance_km:.0f} km da lei",
        HardFilter.CARE_TYPE: AVAILABILITY_TYPE_IT[req.care_type],
        HardFilter.SCHEDULE_OVERLAP: schedule_it(req),
        HardFilter.PERIOD: f"dal {req.start_date:%d/%m/%Y} {end}",
        HardFilter.PETS: "animali in casa" if req.pets_at_home else "nessun animale in casa",
        HardFilter.SMOKING: "si può fumare" if req.smoking_ok else "non fumatrice",
        HardFilter.DRIVER: "patente e auto" if req.needs_driver else "non serve guidare",
        HardFilter.CONDITION_SKILLS: f"esperienza con {skills_it(needed)}"
        if needed
        else "nessuna esperienza particolare",
    }


def checks(req: RequestFacts, cg: CaregiverFacts) -> list[CheckOut]:
    """Every hard filter, passed or not, in their order."""
    result = apply_hard_filters(req, [cg])
    item: Excluded | None = result.excluded[0] if result.excluded else None
    distance = item.distance_km if item else result.kept[0].distance_km
    failed: dict[HardFilter, DifferenceOut] = (
        {d.filter: d for d in differences(req, item)} if item else {}
    )
    requested, offered = _requested(req, distance), _passed(req, cg, distance)
    return [
        CheckOut(
            filter=f,
            passed=f not in failed,
            requested_it=failed[f].requested_it if f in failed else requested[f],
            offered_it=failed[f].offered_it if f in failed else offered[f],
        )
        for f in HardFilter
    ]


def _in_last_search(
    session: Session, request_id: uuid.UUID, caregiver: Caregiver
) -> tuple[WhyNotReason, int | None, int | None, float | None]:
    """Where she ended: reason, place, how many were judged, percent."""
    match = session.scalars(
        select(Match)
        .where(Match.request_id == request_id, Match.status == MatchStatus.COMPLETED)
        .order_by(Match.created_at.desc(), Match.id)
        .limit(1)
    ).first()
    if match is None:
        return WhyNotReason.NOT_SEARCHED, None, None, None
    rows = session.scalars(select(MatchScore).where(MatchScore.match_id == match.id)).all()
    ranked = rank_all(
        [
            ScoredCandidate(
                r.caregiver_id,
                r.distance_km,
                {SoftCriterion(name): CriterionScore(v, "") for name, v in r.scores.items()},
                relevant_years=r.relevant_years,
            )
            for r in rows
        ],
        weights_of(session, match.weights_version),
    )
    caregiver_id = caregiver.id
    first = {c.caregiver_id: c for c in match.candidates}
    for place, scored in enumerate(ranked, start=1):
        if scored.caregiver_id == caregiver_id:
            proposed = caregiver_id in first
            reason = WhyNotReason.PROPOSED if proposed else WhyNotReason.RANKED_LOWER
            return reason, place, len(ranked), scored.percent
    if caregiver_id in first:  # a search older than the saved scores
        shown = first[caregiver_id]
        return WhyNotReason.PROPOSED, shown.rank, None, float(shown.score_percent)
    # Approved or changed since: she may not have passed the filters then.
    same = match.completed_at is not None and caregiver.updated_at <= match.completed_at
    if same and rows and (match.candidates_after_filters or 0) > len(rows):
        return WhyNotReason.NOT_JUDGED, None, len(rows), None
    return WhyNotReason.NOT_THEN, None, None, None


def why_not(session: Session, request_id: uuid.UUID, caregiver_id: uuid.UUID) -> WhyNotOut:
    request = session.get(CareRequest, request_id)
    if request is None:
        raise LookupError(f"care request {request_id} not found")
    caregiver = session.get(Caregiver, caregiver_id)
    if caregiver is None:
        raise LookupError(f"caregiver {caregiver_id} not found")
    recipient = request.care_recipient
    codes = {recipient.municipality_code, caregiver.municipality_code}
    towns = {
        m.istat_code: m
        for m in session.scalars(select(Municipality).where(Municipality.istat_code.in_(codes)))
    }
    req = RequestFacts.from_model(request, *point_of(recipient, towns[recipient.municipality_code]))
    taken = commitments_of(session, [caregiver_id]).get(caregiver_id, ())
    cg = CaregiverFacts.from_model(
        caregiver, *caregiver_point(caregiver, recipient, towns), commitments=taken
    )
    found = checks(req, cg)
    reason, place, judged, percent = _in_last_search(session, request_id, caregiver)
    if caregiver_id in declined_caregivers(session, request_id):
        reason = WhyNotReason.DECLINED
    elif caregiver_id in replaced_caregivers(session, request_id):
        reason = WhyNotReason.REPLACED
    elif reason is not WhyNotReason.PROPOSED and not all(c.passed for c in found):
        reason = WhyNotReason.REQUIREMENTS
    return WhyNotOut(
        caregiver_id=caregiver_id,
        caregiver_name=f"{caregiver.first_name} {caregiver.last_name}",
        reason=reason,
        place=place,
        judged=judged,
        percent=percent,
        checks=found,
    )

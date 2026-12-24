"""What new weights would change in the searches already done (#109).

Only arithmetic on scores already saved, with the same `decide` a search uses: no LLM, and nothing
is written but the audit row. Both sides are computed, the weights in use and the new ones, so equal
weights never show a difference even on searches made with an older version.
"""

import uuid
from collections import defaultdict

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.audit import audit
from app.matching.criteria import SoftCriterion
from app.matching.pipeline import CriterionScore, ScoredCandidate, decide, weighted_percent
from app.matching.service import active_weights
from app.models import Caregiver, Match, MatchScore, User
from app.models.enums import MatchStatus
from app.schemas.admin import MatchPreview, PreviewedCaregiver, WeightsIn, WeightsPreviewOut

LAST_SEARCHES = 50


def _saved(match: Match, scores: list[MatchScore]) -> list[ScoredCandidate]:
    """Everybody judged or, for searches older than `match_scores`, the first three."""
    if scores:
        return [
            ScoredCandidate(
                s.caregiver_id,
                s.distance_km,
                {SoftCriterion(name): CriterionScore(v, "") for name, v in s.scores.items()},
                relevant_years=s.relevant_years,
            )
            for s in scores
        ]
    found = []
    for c in match.candidates:
        numbers = {
            SoftCriterion(name): CriterionScore(value["score"], "")
            for name, value in c.criterion_scores.items()
            if isinstance(value, dict)
        }
        # The saved distance is rounded: with equal percentages the old order stays.
        found.append(ScoredCandidate(c.caregiver_id, float(c.rank), numbers))
    return found


def preview_weights(
    session: Session, body: WeightsIn, user: User, request: Request | None = None
) -> WeightsPreviewOut:
    version, current = active_weights(session)
    matches = session.scalars(
        select(Match)
        .where(Match.status == MatchStatus.COMPLETED, Match.candidates.any())
        .options(selectinload(Match.candidates))
        .order_by(Match.completed_at.desc(), Match.id)
        .limit(LAST_SEARCHES)
    ).all()
    saved: dict[uuid.UUID, list[MatchScore]] = defaultdict(list)
    for row in session.scalars(
        select(MatchScore).where(MatchScore.match_id.in_([m.id for m in matches]))
    ):
        saved[row.match_id].append(row)

    compared = []
    for match in matches:
        pool = _saved(match, saved[match.id])
        # A criterion that did not exist then has no score: that search says nothing.
        if any(set(c.scores) != set(SoftCriterion) for c in pool):
            continue
        before = [c.caregiver_id for c in decide(pool, current)]
        after = [c.caregiver_id for c in decide(pool, dict(body.weights))]
        shown = after + [i for i in before if i not in after]
        compared.append((match, {c.caregiver_id: c for c in pool}, before, after, shown))

    ids = {i for *_, shown in compared for i in shown}
    names = {
        c.id: f"{c.first_name} {c.last_name}"
        for c in session.scalars(select(Caregiver).where(Caregiver.id.in_(ids)))
    }
    searches = [
        MatchPreview(
            match_id=match.id,
            request_id=match.request_id,
            completed_at=match.completed_at,
            only_first_three=not saved[match.id],
            changed=before != after,
            caregivers=[
                PreviewedCaregiver(
                    name=names.get(i, ""),
                    rank_before=before.index(i) + 1 if i in before else None,
                    rank_after=after.index(i) + 1 if i in after else None,
                    percent_before=weighted_percent(pool[i].scores, current),
                    percent_after=weighted_percent(pool[i].scores, body.weights),
                )
                for i in shown
            ],
        )
        for match, pool, before, after, shown in compared
    ]
    audit(
        session,
        user,
        "admin.weights_previewed",
        "scoring_weights",
        str(version),
        request,
        request_ids=[str(s.request_id) for s in searches],
    )
    session.commit()
    return WeightsPreviewOut(searches=searches)

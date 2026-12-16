from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi import HTTPException, Request, status
from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from app.audit import audit
from app.matching.criteria import SoftCriterion
from app.models import Caregiver, CareRequest, LlmCall, Match, ScoringWeights, User
from app.models.enums import MatchOutcome, MatchStatus
from app.schemas.admin import DashboardOut, WeightsIn, WeightsOut


async def validated_weights(body: WeightsIn, request: Request) -> WeightsIn:
    # Pydantic coerces booleans and numeric strings to floats. Check the original
    # JSON numbers too, using the request body already parsed by FastAPI.
    raw = (await request.json())["weights"]
    values = body.weights.values()
    if (
        body.weights.keys() != set(SoftCriterion)
        or any(type(value) not in (int, float) for value in raw.values())
        or not all(0 <= value <= 1.001 for value in values)
        # Compare decimal inputs at the inclusive boundaries. For example,
        # 0.064 + 0.937 rounds above 1.001 in binary floating point.
        or not Decimal("0.999") <= sum(Decimal(str(v)) for v in values) <= Decimal("1.001")
    ):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "all criteria need non-negative weights summing to 1 (tolerance 0.001)",
        )
    return body


def publish_weights(session: Session, body: WeightsIn, user: User, request: Request) -> WeightsOut:
    # The active row changes identity on every save. Serialize writers before
    # reading the latest version, while allowing matches to read the old one.
    session.execute(text("LOCK TABLE scoring_weights IN SHARE ROW EXCLUSIVE MODE"))
    version = (session.scalar(select(func.max(ScoringWeights.version))) or 0) + 1
    session.execute(update(ScoringWeights).where(ScoringWeights.is_active).values(is_active=False))
    row = ScoringWeights(
        version=version,
        weights={key.value: value for key, value in body.weights.items()},
        is_active=True,
    )
    session.add(row)
    # Keep authorship in the audit trail: the demo loader replaces users but
    # preserves scoring_weights, so a user FK here would prevent a demo reset.
    audit(session, user, "admin.weights_created", "scoring_weights", str(version), request)
    session.commit()
    return WeightsOut.model_validate(row)


def dashboard_stats(session: Session) -> DashboardOut:
    now = datetime.now(UTC)
    start = now - timedelta(days=30)
    caregivers = session.execute(select(Caregiver.status, func.count()).group_by(Caregiver.status))
    requests = session.execute(
        select(CareRequest.status, func.count()).group_by(CareRequest.status)
    )
    # Only the volume and spend tiles have a rolling window. A missing reply
    # is neither an acceptance nor a refusal.
    count, accepted, declined, latency = session.execute(
        select(
            func.count().filter(Match.created_at.between(start, now)),
            func.count().filter(Match.outcome == MatchOutcome.ACCEPTED),
            func.count().filter(Match.outcome == MatchOutcome.DECLINED),
            func.avg(Match.completed_at - Match.created_at).filter(
                Match.status == MatchStatus.COMPLETED
            ),
        )
    ).one()
    cost = session.scalar(
        select(func.sum(LlmCall.cost_usd)).where(LlmCall.created_at.between(start, now))
    )
    replies = accepted + declined
    return DashboardOut(
        caregivers_by_status={key.value: n for key, n in caregivers},
        requests_by_status={key.value: n for key, n in requests},
        matches_last_30d=count,
        acceptance_rate=accepted / replies if replies else None,
        llm_cost_usd_last_30d=cost or Decimal(0),
        avg_match_latency_s=latency.total_seconds() if latency is not None else None,
    )

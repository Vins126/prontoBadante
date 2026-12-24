"""D3: the matching run, end to end (see docs/diagrams/sequence-matching.md).

    create_match  -> Match (queued) + Job run_match, request -> matching   (API, one transaction)
    execute_match -> extract -> hard filters -> judge -> decide -> explain -> save  (worker)

Rules: the LLM fills, the code decides (percent and ranking are computed here, never by the
model); no LLM call happens inside an open DB transaction; a run is idempotent (a retry
deletes the match's candidates first); no names or contacts reach a prompt.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, exists, select
from sqlalchemy.orm import Session, selectinload

from app.addresses import caregiver_point, point_of
from app.config import get_settings
from app.llm import LlmClient, LlmOutputError
from app.llm.demo import SIMULATED_MODEL
from app.matching import anonymise, labels, shadow
from app.matching.commitments import commitments_of
from app.matching.criteria import DEFAULT_WEIGHTS, SoftCriterion
from app.matching.declined import left_out
from app.matching.filters import CaregiverFacts, RequestFacts, apply_hard_filters
from app.matching.pipeline import CriterionScore, ScoredCandidate, decide
from app.matching.prompts import PROMPT_VERSION, explain, extract, judge
from app.matching.scores import (
    intimate_care_score,
    is_valid_qualification,
    proximity_score,
    qualifications_score,
)
from app.models import (
    Caregiver,
    CareRecipient,
    CareRequest,
    Job,
    LlmCall,
    Match,
    MatchCandidate,
    MatchScore,
    Municipality,
    ScoringWeights,
)
from app.models.enums import (
    CaregiverStatus,
    FunctionalNeed,
    JobStatus,
    LlmPurpose,
    MatchStatus,
    RequestStatus,
    Skill,
)
from app.notices import Notice, tell_staff

JOB_KIND = "run_match"
STARTABLE = (RequestStatus.IN_REVIEW, RequestStatus.PROPOSED)
# The judge costs one LLM call per candidate: judge at most this many, pre-ranked by code.
MAX_JUDGED = 12
REFS = ("A", "B", "C")
NEUTRAL_SCORE = 3

# To pre-rank candidates before the judge (never a filter, never a score of the real matching), and
# for the answers by rules of the demo without a key (simulated.py).
NEED_SKILL: dict[FunctionalNeed, Skill] = {
    FunctionalNeed.PERSONAL_HYGIENE: Skill.PERSONAL_CARE,
    FunctionalNeed.DRESSING: Skill.PERSONAL_CARE,
    FunctionalNeed.MEDICATION_REMINDERS: Skill.PERSONAL_CARE,
    FunctionalNeed.TRANSFERS: Skill.MOBILITY,
    FunctionalNeed.WALKING_SUPPORT: Skill.MOBILITY,
    FunctionalNeed.FEEDING: Skill.NUTRITION,
    FunctionalNeed.COOKING: Skill.NUTRITION,
    FunctionalNeed.NIGHT_SUPERVISION: Skill.SUPERVISION,
    FunctionalNeed.COGNITIVE_SUPPORT: Skill.DEMENTIA,
    FunctionalNeed.HOUSEHOLD: Skill.HOUSEHOLD,
    FunctionalNeed.SHOPPING_ERRANDS: Skill.ACCOMPANIMENT,
    FunctionalNeed.ACCOMPANIMENT: Skill.ACCOMPANIMENT,
    FunctionalNeed.COMPANIONSHIP: Skill.COMPANIONSHIP,
}

Progress = Callable[[int, str], None]


class MatchConflictError(Exception):
    """The request is not in a state that allows a new match run (HTTP 409)."""


def _no_progress(_percent: int, _message: str) -> None:
    return None


def active_weights(session: Session) -> tuple[int, dict[SoftCriterion, float]]:
    row = session.scalar(
        select(ScoringWeights)
        .where(ScoringWeights.is_active)
        .order_by(ScoringWeights.version.desc())
        .limit(1)
    )
    if row is None:
        raise RuntimeError("no active scoring_weights row (migration 0002 seeds version 1)")
    weights = {SoftCriterion(k): float(v) for k, v in row.weights.items()}
    return row.version, weights or dict(DEFAULT_WEIGHTS)


def weights_of(session: Session, version: int) -> dict[SoftCriterion, float]:
    """The weights a match was created with (an admin may activate new ones meanwhile)."""
    row = session.get(ScoringWeights, version)
    if row is None:
        raise RuntimeError(f"scoring_weights version {version} not found")
    return {SoftCriterion(k): float(v) for k, v in row.weights.items()}


def create_match(
    session: Session, request_id: uuid.UUID, *, enqueue: bool = True
) -> tuple[Match, Job | None]:
    """Create a queued match (and its job) and set the request to `matching`. Commits."""
    request = session.get(CareRequest, request_id, with_for_update=True)
    if request is None:
        raise LookupError(f"care request {request_id} not found")
    if request.status not in STARTABLE:
        raise MatchConflictError(
            f"request is {request.status.value}: matching needs in_review or proposed"
        )
    weights_version, _ = active_weights(session)
    match = Match(
        request_id=request.id,
        status=MatchStatus.QUEUED,
        model=get_settings().llm_model,
        prompt_version=PROMPT_VERSION,
        weights_version=weights_version,
    )
    session.add(match)
    session.flush()
    job = None
    if enqueue:
        job = Job(kind=JOB_KIND, payload={"match_id": str(match.id)})
        session.add(job)
    request.status = RequestStatus.MATCHING
    session.commit()
    return match, job


@dataclass(frozen=True)
class Pool:
    """Plain data captured inside the first transaction, used while no transaction is open."""

    request_id: uuid.UUID
    form: dict[str, object]
    free_text: str
    weights: dict[SoftCriterion, float]
    kept: list[tuple[uuid.UUID, float, dict[str, object], dict[SoftCriterion, CriterionScore]]]
    candidates_after_filters: int
    # The same for everybody: what the family did not ask about is not left to the judge.
    neutral: dict[SoftCriterion, CriterionScore]
    relevant_years: dict[uuid.UUID, int]


def _prescore(
    cg: Caregiver, needs: frozenset[FunctionalNeed], code: dict[SoftCriterion, CriterionScore]
) -> int:
    skills = {s.skill for s in cg.skills}
    covered = sum(1 for n in needs if NEED_SKILL.get(n) in skills)
    return covered * 2 + sum(c.score for c in code.values())


def _relevant_years(cg: Caregiver, needs: frozenset[FunctionalNeed]) -> int:
    wanted = {NEED_SKILL[n] for n in needs}
    return sum(s.years_experience for s in cg.skills if s.skill in wanted)


def _neutral(recipient: CareRecipient) -> dict[SoftCriterion, CriterionScore]:
    """The rubric gives 3 to what is not relevant. With nothing asked the model gave 3, 4 or 5 to
    the same profile, which was enough to swap the first two (evals of #93)."""
    neutral = {}
    if not recipient.diet and not recipient.cooking_habits:
        neutral[SoftCriterion.HABITS] = CriterionScore(
            NEUTRAL_SCORE, "La famiglia non ha indicato una dieta né abitudini in cucina"
        )
    if not recipient.religious_practices_to_respect:
        neutral[SoftCriterion.RELIGIOUS_RESPECT] = CriterionScore(
            NEUTRAL_SCORE, "La famiglia non ha indicato pratiche religiose da rispettare"
        )
    return neutral


def load_pool(session: Session, match: Match, today: date) -> Pool:
    request = session.scalar(
        select(CareRequest)
        .where(CareRequest.id == match.request_id)
        .options(
            selectinload(CareRequest.care_recipient).selectinload(CareRecipient.requester),
            selectinload(CareRequest.requester),
        )
    )
    assert request is not None
    recipient = request.care_recipient
    towns = {m.istat_code: m for m in session.scalars(select(Municipality))}
    req_facts = RequestFacts.from_model(
        request, *point_of(recipient, towns[recipient.municipality_code])
    )
    caregivers = session.scalars(
        select(Caregiver)
        .where(
            Caregiver.status == CaregiverStatus.ACTIVE,
            Caregiver.id.not_in(left_out(session, request.id)),
        )
        .options(
            selectinload(Caregiver.languages),
            selectinload(Caregiver.skills),
            selectinload(Caregiver.qualifications),
            selectinload(Caregiver.availabilities),
        )
    ).all()
    by_id = {c.id: c for c in caregivers}
    taken = commitments_of(session, by_id.keys())
    facts = [
        CaregiverFacts.from_model(
            c, *caregiver_point(c, recipient, towns), commitments=taken.get(c.id, ())
        )
        for c in caregivers
    ]
    result = apply_hard_filters(req_facts, facts)

    scored = []
    for kept in result.kept:
        cg = by_id[kept.caregiver.id]
        code = {
            SoftCriterion.PROXIMITY: CriterionScore(
                proximity_score(kept.distance_km, cg.max_distance_km),
                f"{kept.distance_km:.1f} km su un raggio di {cg.max_distance_km} km",
            ),
            SoftCriterion.QUALIFICATIONS: CriterionScore(
                qualifications_score(cg.qualifications, on=today),
                _qualifications_reason(cg, today),
            ),
            SoftCriterion.INTIMATE_CARE_PREFERENCE: CriterionScore(
                intimate_care_score(request.intimate_care_gender_preference, cg.gender),
                "Preferenza per la cura intima"
                if request.intimate_care_gender_preference
                else "Nessuna preferenza indicata",
            ),
        }
        profile = anonymise.caregiver_profile(
            cg,
            distance_km=kept.distance_km,
            today=today,
            extra_names=anonymise.request_names(request),
        )
        scored.append((_prescore(cg, req_facts.needs, code), kept, profile, code))
    scored.sort(key=lambda x: (-x[0], x[1].distance_km, x[1].caregiver.id))
    weights = weights_of(session, match.weights_version)
    return Pool(
        request_id=request.id,
        form=anonymise.request_form(request, today=today),
        free_text=anonymise.free_text(request),
        weights=weights,
        kept=[(k.caregiver.id, k.distance_km, p, c) for _, k, p, c in scored[:MAX_JUDGED]],
        candidates_after_filters=len(result.kept),
        neutral=_neutral(recipient),
        relevant_years={
            k.caregiver.id: _relevant_years(by_id[k.caregiver.id], req_facts.needs)
            for k in result.kept
        },
    )


def _qualifications_reason(caregiver: Caregiver, today: date) -> str:
    valid = labels.labelled(
        labels.QUALIFICATION,
        {q.type for q in caregiver.qualifications if is_valid_qualification(q, today)},
    )
    if not valid:
        return "Nessuna qualifica verificata e non scaduta"
    return f"Verificate e non scadute: {', '.join(valid)}"


def _pinned_today() -> date | None:
    """MATCHING_TODAY, only where prompts must match recordings: never with a live model."""
    settings = get_settings()
    return settings.matching_today if settings.llm_mode in ("replay", "record", "demo") else None


def judge_pool(
    client: LlmClient,
    pool: Pool,
    needs: dict[str, Any],
    *,
    match_id: uuid.UUID | None = None,
    progress: Progress = _no_progress,
) -> list[ScoredCandidate]:
    """One LLM call per candidate; the criteria that code can measure are never asked."""
    candidates = []
    total = len(pool.kept)
    for i, (caregiver_id, distance, profile, code) in enumerate(pool.kept, start=1):
        progress(25 + int(55 * (i - 1) / max(total, 1)), f"Valutazione candidate {i}/{total}")
        verdict = client.complete_json(
            judge.build(needs, pool.form, profile),
            judge.JudgeOut,
            purpose=LlmPurpose.JUDGE,
            match_id=match_id,
        )
        scores = {c: CriterionScore(j.score, j.reason) for c, j in verdict.by_criterion().items()}
        candidates.append(
            ScoredCandidate(
                caregiver_id,
                distance,
                scores={**scores, **code, **pool.neutral},
                relevant_years=pool.relevant_years[caregiver_id],
            )
        )
    return candidates


def execute_match(
    session: Session,
    match_id: uuid.UUID,
    client: LlmClient,
    *,
    progress: Progress = _no_progress,
    today: date | None = None,
) -> Match:
    """Run one match. Safe to retry: previous candidates of the match are deleted first."""
    today = today or _pinned_today() or datetime.now(UTC).date()

    # 1. One short transaction: reset, mark running, capture everything the LLM steps need.
    match = session.get(Match, match_id, with_for_update=True)
    if match is None:
        raise LookupError(f"match {match_id} not found")
    session.execute(delete(MatchCandidate).where(MatchCandidate.match_id == match_id))
    match.status = MatchStatus.RUNNING
    match.error = None
    pool = load_pool(session, match, today)
    session.commit()  # the match row exists before any LLM call (DbCallLogger FK)

    # 2. LLM steps, no transaction open.
    progress(10, "Analisi della richiesta")
    needs = client.complete_json(
        extract.build(pool.form, pool.free_text),
        extract.ExtractedNeeds,
        purpose=LlmPurpose.EXTRACT,
        match_id=match_id,
    )
    needs_data = needs.model_dump()
    progress(25, "Filtri")

    candidates = judge_pool(client, pool, needs_data, match_id=match_id, progress=progress)
    profiles = {caregiver_id: profile for caregiver_id, _, profile, _ in pool.kept}
    top = decide(candidates, pool.weights)
    explanations: dict[str, explain.CandidateExplanation] = {}
    if top:
        progress(85, "Spiegazioni")
        payload = [
            {
                "ref": ref,
                "distanza_km": round(c.distance_km, 1),
                "profilo": profiles[c.caregiver_id],
                # In words: a number sent here comes back in the operator's text (#72).
                "giudizi": {
                    labels.CRITERION[k]: {
                        "giudizio": labels.judgement(v.score),
                        "motivo": v.reason,
                    }
                    for k, v in c.scores.items()
                },
            }
            for ref, c in zip(REFS, top, strict=False)
        ]
        out = client.complete_json(
            explain.build(needs_data, payload),
            explain.ExplainOut,
            purpose=LlmPurpose.EXPLAIN,
            match_id=match_id,
        )
        explanations = {e.ref: e for e in out.candidates}
        missing = [r for r in REFS[: len(top)] if r not in explanations]
        if missing:
            raise LlmOutputError(f"{explain.VERSION}: no explanation for {missing}")

    # 3. One transaction: save the result.
    match = session.get(Match, match_id, with_for_update=True)
    assert match is not None
    session.execute(delete(MatchCandidate).where(MatchCandidate.match_id == match_id))
    for rank, (ref, c) in enumerate(zip(REFS, top, strict=False), start=1):
        session.add(
            MatchCandidate(
                match_id=match_id,
                caregiver_id=c.caregiver_id,
                rank=rank,
                score_percent=Decimal(str(c.percent)),
                criterion_scores={
                    k.value: {"score": v.score, "reason": v.reason} for k, v in c.scores.items()
                },
                distance_km=Decimal(str(round(c.distance_km, 1))),
                strengths=list(explanations[ref].strengths),
                weaknesses=list(explanations[ref].weaknesses),
            )
        )
    session.execute(delete(MatchScore).where(MatchScore.match_id == match_id))
    session.add_all(
        MatchScore(
            match_id=match_id,
            caregiver_id=c.caregiver_id,
            distance_km=c.distance_km,
            relevant_years=c.relevant_years,
            scores={k.value: v.score for k, v in c.scores.items()},
        )
        for c in candidates
    )
    match.status = MatchStatus.COMPLETED
    if _simulated(session, match_id):
        match.model = SIMULATED_MODEL
    match.candidates_after_filters = pool.candidates_after_filters
    match.completed_at = datetime.now(UTC)
    request = session.get(CareRequest, pool.request_id)
    assert request is not None
    request.extracted = needs_data
    # Nothing to propose: back to the operator, who contacts the family or edits the request.
    request.status = RequestStatus.PROPOSED if top else RequestStatus.IN_REVIEW
    session.commit()
    shadow.log_ranking(match_id, candidates, pool.weights)
    progress(100, "Completato")
    return match


def _simulated(session: Session, match_id: uuid.UUID) -> bool:
    """Some answers came from rules, not from a model: the page of the match says so."""
    return bool(
        session.scalar(
            select(exists().where(LlmCall.match_id == match_id, LlmCall.model == SIMULATED_MODEL))
        )
    )


def fail_match(session: Session, match_id: uuid.UUID, error: str) -> None:
    """Give up on a run: match failed, request back to in_review so it can be retried."""
    match = session.get(Match, match_id)
    if match is None:
        return
    match.status = MatchStatus.FAILED
    match.error = error[:500]
    request = session.get(CareRequest, match.request_id)
    if request is not None and request.status is RequestStatus.MATCHING:
        request.status = RequestStatus.IN_REVIEW
        tell_staff(session, request.id, Notice.MATCH_FAILED)
    session.commit()


def job_match_id(job: Job) -> uuid.UUID:
    return uuid.UUID(str(job.payload["match_id"]))


__all__ = [
    "JOB_KIND",
    "JobStatus",
    "MatchConflictError",
    "active_weights",
    "create_match",
    "execute_match",
    "fail_match",
    "job_match_id",
]

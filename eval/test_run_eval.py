"""Runner tests: metrics, replay smoke, faithfulness judge, live-mode guard.

No test here calls a real LLM. The scratch-schema test needs PostgreSQL and
runs only when EVAL_TEST_DATABASE_URL is set.
"""

import json
import os
from decimal import Decimal
from pathlib import Path

import pytest
import run_eval
from sqlalchemy import select

from app.models import LlmCall
from app.models.enums import LlmPurpose

SMOKE_CASE = "dementia-night-01"


def _case(case_id: str = SMOKE_CASE) -> run_eval.EvalCase:
    return run_eval.load_cases(only=[case_id])[0]


def _outcome(*ids: str) -> run_eval.PipelineOutcome:
    return run_eval.PipelineOutcome(
        ranked=tuple(run_eval.CandidateResult(caregiver_id=cid) for cid in ids),
        model="test-model",
        prompt_versions=("judge@1",),
        weights_version=1,
        cost_usd=0.0,
    )


# --------------------------------------------------------------------- metrics


def test_metrics_hit_mrr_and_exclusions() -> None:
    case = _case()
    outcome = _outcome(
        "cg-night-dementia-good", "cg-night-supervision-only", "cg-night-dementia-expert"
    )
    result = run_eval.score_case(case, outcome, run_eval.FaithfulnessResult(total=4, unsupported=1))
    assert result.hit_at_3 == pytest.approx(2 / 3)
    assert result.reciprocal_rank == pytest.approx(1 / 3)  # expected_first at rank 3
    assert result.exclusion_violations == ["cg-night-supervision-only"]
    assert result.expected_first_ok is False
    assert result.faithfulness == pytest.approx(0.75)


def test_metrics_empty_result() -> None:
    case = _case("empty-result-01")
    empty = run_eval.score_case(
        case, _outcome(), run_eval.FaithfulnessResult(total=0, unsupported=0)
    )
    assert empty.hit_at_3 == 1.0
    assert empty.reciprocal_rank is None
    assert empty.faithfulness is None

    pool_id = case.caregivers[0].id
    wrong = run_eval.score_case(
        case, _outcome(pool_id), run_eval.FaithfulnessResult(total=0, unsupported=0)
    )
    assert wrong.hit_at_3 == 0.0
    assert wrong.exclusion_violations == [pool_id]


def test_metrics_reject_outside_pool_and_duplicates() -> None:
    case = _case()
    with pytest.raises(run_eval.EvalError, match="outside the pool"):
        run_eval.score_case(
            case, _outcome("cg-not-in-pool"), run_eval.FaithfulnessResult(total=0, unsupported=0)
        )
    with pytest.raises(run_eval.EvalError, match="twice"):
        run_eval.score_case(
            case,
            _outcome("cg-night-dementia-expert", "cg-night-dementia-expert"),
            run_eval.FaithfulnessResult(total=0, unsupported=0),
        )


def test_aggregate() -> None:
    case = _case()
    perfect = run_eval.score_case(
        case,
        _outcome("cg-night-dementia-expert", "cg-night-dementia-good", "cg-night-dementia-basic"),
        run_eval.FaithfulnessResult(total=7, unsupported=0),
    )
    metrics = run_eval.aggregate([perfect])
    assert metrics["hit_at_3"] == 1.0
    assert metrics["mrr"] == 1.0
    assert metrics["exclusion_violations"] == 0
    assert metrics["expected_first_accuracy"] == 1.0
    assert metrics["faithfulness"] == 1.0


# --------------------------------------------------------------------- replay


def test_runner_replay_smoke_one_case() -> None:
    summary = run_eval.run_cases([_case()], mode="replay")
    assert summary.mode == "replay"
    assert summary.model == "replay-fixture"
    assert summary.metrics["hit_at_3"] == 1.0
    assert summary.metrics["mrr"] == 1.0
    assert summary.metrics["exclusion_violations"] == 0
    assert summary.metrics["faithfulness"] == 1.0
    assert summary.cost_usd == 0.0
    assert summary.judge_llm_calls == 1
    assert run_eval.FAITHFULNESS_PROMPT_VERSION in summary.prompt_versions


def test_replay_missing_recording_is_a_clear_error() -> None:
    with pytest.raises(run_eval.EvalError, match="no replay recording"):
        run_eval.run_cases([_case("live-in-pets-01")], mode="replay")


def test_cli_replay_smoke_appends_only_when_asked(tmp_path: Path, capsys) -> None:
    results = tmp_path / "results.jsonl"
    code = run_eval.main(["--mode", "replay", "--case", SMOKE_CASE, "--results-file", str(results)])
    assert code == 0
    output = json.loads(capsys.readouterr().out)
    assert output["mode"] == "replay"
    assert output["results_appended_to"] == str(results)
    lines = results.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    line = json.loads(lines[0])
    assert line["model"] == "replay-fixture"
    assert line["weights_version"] == 1
    assert line["metrics"]["hit_at_3"] == 1.0
    assert line["per_case"][0]["case_id"] == SMOKE_CASE
    assert "date" in line and "cost_usd" in line
    assert line["commit"]


def test_cli_replay_without_append_flag_writes_nothing(tmp_path: Path, capsys, monkeypatch) -> None:
    monkeypatch.setattr(run_eval, "RESULTS_FILE", tmp_path / "results.jsonl")
    code = run_eval.main(["--mode", "replay", "--case", SMOKE_CASE])
    assert code == 0
    output = json.loads(capsys.readouterr().out)
    assert output["results_appended_to"] is None
    assert not (tmp_path / "results.jsonl").exists()


# --------------------------------------------------------------------- judge


def test_faithfulness_prompt_is_versioned_and_anonymised() -> None:
    case = _case()
    recording = run_eval.load_recording(SMOKE_CASE)
    prompt = run_eval.build_faithfulness_prompt(case, run_eval.replay_outcome(recording))
    assert prompt.name == "eval_faithfulness"
    assert prompt.version == "eval_faithfulness@1"
    for leaked in (
        "Anna",
        "Esempio",
        "@example.org",
        "+39 000",
        "demo-password-not-real",
        "1982-04-12",
    ):
        assert leaked not in prompt.user, leaked
    assert "<candidates>" in prompt.user and "</candidates>" in prompt.user
    assert "Dodici anni di esperienza" in prompt.user


def test_faithfulness_judge_logged_in_llm_calls() -> None:
    case = _case()
    recording = run_eval.load_recording(SMOKE_CASE)
    session = run_eval._replay_session()
    try:
        judge = run_eval.RecordedJudgeClient(recording.judge, session=session)
        result = run_eval.judge_faithfulness(judge, case, run_eval.replay_outcome(recording))
        assert result.total == 7
        assert result.unsupported == 0
        rows = session.scalars(select(LlmCall)).all()
        assert len(rows) == 1
        assert rows[0].purpose is LlmPurpose.EVAL_JUDGE
        assert rows[0].prompt_version == run_eval.FAITHFULNESS_PROMPT_VERSION
        assert rows[0].success is True
    finally:
        session.close()


class _FakeJudge:
    def __init__(self, verdict: run_eval.FaithfulnessVerdict) -> None:
        self.verdict = verdict
        self.purposes: list[LlmPurpose] = []

    def complete_json(self, prompt, schema, *, purpose):
        self.purposes.append(purpose)
        return schema.model_validate(self.verdict.model_dump())


def test_faithfulness_counts_unsupported_claims() -> None:
    case = _case()
    outcome = run_eval.PipelineOutcome(
        ranked=(
            run_eval.CandidateResult(
                caregiver_id="cg-night-dementia-expert",
                strengths=("Dodici anni con la demenza.", "Parla cinque lingue."),
            ),
        ),
        model="test",
        prompt_versions=(),
        weights_version=1,
    )
    judge = _FakeJudge(
        run_eval.FaithfulnessVerdict(
            claims=[
                run_eval.ClaimVerdict(
                    candidate_rank=1,
                    claim="Dodici anni con la demenza.",
                    supported=True,
                    evidence="dementia skill, 12 years",
                ),
                run_eval.ClaimVerdict(
                    candidate_rank=1,
                    claim="Parla cinque lingue.",
                    supported=False,
                    evidence="only Italian is listed",
                ),
            ]
        )
    )
    result = run_eval.judge_faithfulness(judge, case, outcome)
    assert judge.purposes == [LlmPurpose.EVAL_JUDGE]
    assert result.total == 2
    assert result.unsupported == 1
    assert result.faithfulness == 0.5


def test_faithfulness_judge_must_verdict_every_claim() -> None:
    case = _case()
    outcome = run_eval.PipelineOutcome(
        ranked=(
            run_eval.CandidateResult(
                caregiver_id="cg-night-dementia-expert", strengths=("A.", "B.")
            ),
        ),
        model="test",
        prompt_versions=(),
        weights_version=1,
    )
    judge = _FakeJudge(
        run_eval.FaithfulnessVerdict(
            claims=[
                run_eval.ClaimVerdict(
                    candidate_rank=1, claim="A.", supported=True, evidence="stated"
                ),
            ]
        )
    )
    with pytest.raises(run_eval.EvalError, match="did not verdict"):
        run_eval.judge_faithfulness(judge, case, outcome)


# --------------------------------------------------------------------- live guard


def test_live_mode_without_database_url_stops(capsys) -> None:
    code = run_eval.main(["--mode", "live", "--case", SMOKE_CASE, "--database-url", ""])
    assert code == 2
    assert "DATABASE_URL" in capsys.readouterr().err


def test_live_mode_without_pipeline_stops_honestly(monkeypatch) -> None:
    def not_ready():
        raise run_eval.EvalNotReadyError("pipeline (issue D3) is not available")

    monkeypatch.setattr(run_eval, "_live_pipeline_callable", not_ready)
    with pytest.raises(run_eval.EvalNotReadyError, match="D3"):
        run_eval.run_cases(
            [_case()], mode="live", database_url="postgresql+psycopg://u:p@localhost/db"
        )


def test_scratch_schema_rejects_non_postgres() -> None:
    with (
        pytest.raises(run_eval.EvalError, match="PostgreSQL"),
        run_eval.scratch_schema("sqlite://"),
    ):
        pass


def test_load_case_rejects_unknown_municipality() -> None:
    case = _case()
    broken = case.model_copy(deep=True)
    broken.caregivers[0].application.municipality_code = "999999"
    with pytest.raises(run_eval.EvalError, match="municipality"):
        run_eval.load_case_into_session(None, broken)


@pytest.mark.skipif(
    not os.environ.get("EVAL_TEST_DATABASE_URL"),
    reason="EVAL_TEST_DATABASE_URL not set (needs PostgreSQL)",
)
def test_scratch_schema_loads_case_and_is_dropped() -> None:
    from sqlalchemy import create_engine, func, text
    from sqlalchemy import select as sa_select
    from sqlalchemy.orm import Session

    from app.models import Caregiver, CareRequest, ScoringWeights
    from app.models.enums import CaregiverStatus, RequestStatus

    url = os.environ["EVAL_TEST_DATABASE_URL"]
    case = _case()

    def scratch_count() -> int:
        engine = create_engine(url)
        try:
            with engine.connect() as connection:
                return (
                    connection.scalar(
                        text(
                            "SELECT count(*) FROM pg_namespace WHERE nspname LIKE 'eval_scratch_%'"
                        )
                    )
                    or 0
                )
        finally:
            engine.dispose()

    before = scratch_count()
    with run_eval.scratch_schema(url) as session:
        loaded = run_eval.load_case_into_session(
            session, case, weights_version=7, weights={"skills_fit": 1.0}
        )
        session.commit()
        caregivers = session.scalars(sa_select(Caregiver)).all()
        assert len(caregivers) == len(case.caregivers)
        assert all(c.status is CaregiverStatus.ACTIVE for c in caregivers)
        assert all(q.verified_at is not None for c in caregivers for q in c.qualifications)
        request = session.get(CareRequest, loaded.request_id)
        assert request is not None
        assert request.status is RequestStatus.IN_REVIEW
        weights = session.scalars(sa_select(ScoringWeights)).all()
        assert len(weights) == 1 and weights[0].is_active
        assert weights[0].version == 7
        assert weights[0].weights == {"skills_fit": 1.0}
        assert set(loaded.caregiver_uuids) == {c.id for c in case.caregivers}
        assert session.scalar(sa_select(func.count()).select_from(Caregiver)) == 6
        assert isinstance(session, Session)
    assert scratch_count() == before


def test_active_weights_fallback_when_tables_missing() -> None:
    assert run_eval._active_weights("sqlite://") is None


@pytest.mark.skipif(
    not os.environ.get("EVAL_TEST_DATABASE_URL"),
    reason="EVAL_TEST_DATABASE_URL not set (needs PostgreSQL)",
)
def test_live_run_keeps_failures_and_stops_at_the_spending_cap() -> None:
    """#93: a failed case is reported and paid for, and no case starts past the cap."""
    from sqlalchemy import insert

    from app.llm import LlmOutputError
    from app.models import LlmCall

    cases = [_case(), _case("live-in-pets-01"), _case()]
    started = []

    def pipeline(session, request_id):  # type: ignore[no-untyped-def]
        started.append(request_id)
        session.execute(
            insert(LlmCall).values(
                purpose=LlmPurpose.JUDGE,
                model="fake",
                prompt_version="judge@0",
                attempt=1,
                success=False,
                latency_ms=1,
                cost_usd=Decimal("0.60"),
            )
        )
        session.commit()
        raise LlmOutputError("three invalid answers")

    with pytest.raises(run_eval.EvalError) as info:
        run_eval.run_cases(
            cases,
            mode="live",
            database_url=os.environ["EVAL_TEST_DATABASE_URL"],
            pipeline_callable=pipeline,
            max_cost=1.0,
        )
    assert len(started) == 2  # 0.60, then 1.20: the third case never starts
    assert "three invalid answers" in str(info.value)


def test_results_row_says_how_many_cases_were_scored() -> None:
    summary = run_eval.run_cases([_case()], mode="replay")
    summary.not_scored = {"live-in-pets-01": "LlmOutputError: no answer"}
    row = summary.markdown_row()
    assert "| 1/2 |" in row
    assert row.count("|") == run_eval.RESULTS_HEADER.splitlines()[0].count("|")


@pytest.mark.skipif(
    not os.environ.get("EVAL_TEST_DATABASE_URL"),
    reason="EVAL_TEST_DATABASE_URL not set (needs PostgreSQL)",
)
def test_live_run_logs_llm_calls_in_the_scratch_schema_only(monkeypatch) -> None:
    """#38: pipeline and judge calls go to the scratch llm_calls, linked to the match."""
    from sqlalchemy import create_engine, func, text
    from sqlalchemy import select as sa_select
    from sqlalchemy.orm import Session

    import app.llm
    from app.llm.calllog import CallRecord
    from app.matching.pipeline import run_match
    from app.models import LlmCall
    from tests.test_matching_pipeline import FakeLlm

    url = os.environ["EVAL_TEST_DATABASE_URL"]
    app_engine = create_engine(url)

    def app_llm_calls() -> int:
        with app_engine.connect() as connection:
            exists = connection.scalar(text("SELECT to_regclass('public.llm_calls')"))
            if exists is None:
                return 0
            return connection.scalar(text("SELECT count(*) FROM public.llm_calls")) or 0

    class PipelineAndJudge(FakeLlm):
        """FakeLlm answers for extract/judge/explain; the eval judge supports every claim."""

        def complete_json(self, prompt, schema, *, purpose, match_id=None):  # type: ignore[no-untyped-def]
            self.prompts.append(prompt)
            self._logger.log(
                CallRecord(
                    purpose=purpose,
                    model="fake",
                    prompt_version=prompt.version,
                    attempt=1,
                    success=True,
                    cost_usd=Decimal("0.001"),
                    match_id=match_id,
                )
            )
            if schema is not run_eval.FaithfulnessVerdict:
                return schema.model_validate(self._answer(prompt, schema))
            claims = [
                {"candidate_rank": rank, "claim": claim, "supported": True, "evidence": "profilo"}
                for rank in (1, 2, 3)
                for claim in ("Vicina", "Esperta", "Da verificare")
            ]
            return schema.model_validate({"claims": claims})

    loggers = []

    def fake_get_llm_client(logger=None):  # type: ignore[no-untyped-def]
        loggers.append(logger)
        return PipelineAndJudge(logger)

    monkeypatch.setattr(app.llm, "get_llm_client", fake_get_llm_client)
    matches = []

    def pipeline(session: Session, request_id):  # type: ignore[no-untyped-def]
        match_id = run_match(session, request_id)
        linked = session.scalar(
            sa_select(func.count()).select_from(LlmCall).where(LlmCall.match_id == match_id)
        )
        matches.append((match_id, linked))
        return match_id

    before = app_llm_calls()
    try:
        summary = run_eval.run_cases(
            [_case()], mode="live", database_url=url, pipeline_callable=pipeline
        )
    finally:
        after = app_llm_calls()
        app_engine.dispose()

    assert after == before  # nothing written to the application's llm_calls
    assert len(loggers) == 2 and all(logger is not None for logger in loggers)
    [(_, linked)] = matches
    assert linked and linked >= 3  # extract + judge(s) + explain, linked to the match
    assert summary.judge_llm_calls == 1
    assert summary.cost_usd is not None  # judge cost read from the scratch schema

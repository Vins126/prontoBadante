# Matching evals

Offline benchmark of match quality. Not run in CI (a live run calls the real LLM and
costs money); run it on demand after any prompt, model or weights change.
Spec: `docs/specs/D4-eval-set.md`.

- `cases/`: 17 hand-written synthetic cases with the expected outcome (see
  `cases/README.md` for the format).
- `run_eval.py`: loads cases, runs the pipeline, computes hit@3, MRR, exclusion
  violations and faithfulness of the explanations (offline LLM judge).
- `recordings/`: hand-written replay fixtures for the runner smoke test. They are
  **not** model results and must never be reported as benchmark scores.
- `results.jsonl`: one line per live run (date, mode, model, judge model, prompt
  versions, weights version, metrics, cost, per-case detail).
- `test_eval_cases.py`, `test_run_eval.py`: tests that need no LLM.

## Status

The case set, metrics, faithfulness judge and scratch-schema loading are ready, and so are the
LLM client and the matching pipeline they call. **No live run has happened yet** (#93): it
needs an OpenRouter key and costs money. That is why the results table below is empty; the
replay fixture is not a result.

## Validate the cases (no LLM, no database)

```bash
cd api && uv run pytest ../eval -q
```

This validates every case against the API schemas (`CareRequestIn`,
`CaregiverApplicationIn`), checks the required situation coverage, proves every
`must_include_top3` caregiver passes the documented hard filters, proves the
empty-result case really has nobody passing, and checks there is no real
personal data (only `example.org` emails, `+39 000` phones, `Esempio` surnames,
demo password, no nationality/religion/ethnicity fields).

## Replay smoke test (no LLM, no cost)

```bash
cd api && LLM_MODE=replay uv run python ../eval/run_eval.py --case dementia-night-01
```

Runs the recorded fixture for that case through loading, metrics, the
faithfulness judge (logged in an in-memory `llm_calls` table with purpose
`eval_judge`) and the summary printer. Replay runs are not appended to
`results.jsonl` unless you pass `--append-results` or `--results-file PATH`,
so a plumbing check can never pollute the benchmark history.

## Live run (real pipeline, real LLM, costs money)

```bash
cd api
LLM_MODE=live \
DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/prontobadante \
LLM_MODEL=meta/muse-ember-1.1 \
uv run python ../eval/run_eval.py
```

For each case the runner:

1. creates a scratch PostgreSQL schema (`eval_scratch_<random>`) in the
   `DATABASE_URL` database and creates all tables inside it, so the
   application's own data is never touched;
2. loads the municipalities, the admin-active scoring weights copied from
   the application database (falling back to the seeded v1 defaults), the
   caregiver pool as
   `active` with verified qualifications (the certified pool after operator
   review) and the request as `in_review` with confirmed consent;
3. runs the matching pipeline (`app.matching.pipeline.run_match(session,
   request_id)`, the adapter contract defined in `run_eval.py`);
4. judges the strengths/weaknesses for faithfulness with the versioned prompt
   `eval_faithfulness@1` through the D1 LLM client, which logs the call in
   `llm_calls` with purpose `eval_judge`. Pipeline and judge calls are logged in
   the scratch schema's `llm_calls`, never in the application's table;
5. drops the scratch schema (unless `--keep-scratch`) and appends one JSON
   line to `results.jsonl` (unless `--no-append`).

Use `--case CASE_ID` (repeatable) to run a subset. A subset run is still
appended with its case list in `per_case`, so partial runs stay distinguishable
from full ones.

## How to read the metrics

- **hit@3**: mean recall@3 of `must_include_top3`. For the empty-result case it
  is 1 only when the pipeline also returns nobody. 1.0 means every expected
  caregiver was proposed.
- **MRR**: mean reciprocal rank of `expected_first` when a case sets it,
  otherwise of the first expected caregiver in the ranking. The empty-result
  case is excluded. 1.0 means the expected caregiver was always first.
- **Exclusion violations**: how many `must_exclude` caregivers appeared in a
  top 3, in total and per case. Anything above 0 is a hard-filter or ranking
  bug worth investigating case by case in `per_case`.
- **Expected-first accuracy**: share of cases with an `expected_first` where it
  actually ranked first.
- **Faithfulness**: supported claims / total claims in the strengths and
  weaknesses, judged claim by claim against the anonymised request and
  profiles. `unsupported_claims` is the raw count. A claim is unsupported when
  it invents or overstates a fact, or leans on nationality, religion, ethnicity
  or gender stereotypes instead of the supplied data.
- **Cost**: sum of `llm_calls.cost_usd` for the match plus the faithfulness
  judge calls, when both were logged in the scratch schema. If either part
  was logged elsewhere or not at all, cost is `null`: unknown is reported
  as unknown, never as zero or as a partial sum. Replay cost is 0.

Results are only comparable within the same prompt versions and weights
version, which is why every line records them. Changing the faithfulness
prompt means bumping `FAITHFULNESS_PROMPT_VERSION` in `run_eval.py`.

## Latest results

No live run yet (#93, see Status above).

| Date | Model | Prompts | Weights | hit@3 | MRR | Violations | Faithfulness | Cost USD |
|---|---|---|---|---|---|---|---|---|
| - | - | - | - | - | - | - | - | - |

## Notes

- PyYAML is used to read the cases. It is currently a transitive dependency of
  the API environment (`uvicorn[standard]`), not a direct one, because this
  issue may only touch `eval/**`. Promoting it to a direct dependency in
  `api/pyproject.toml` belongs to a follow-up that is allowed to touch `api/`.
- The judge and the pipeline only ever see anonymised data: no names, emails,
  phones or birth dates, in line with `AGENTS.md`.

## Phone calls (`phone_calls.py`)

Invented calls to the voice assistant, spoken by a synthetic voice and spoiled like a phone line. No LLM
and no cost, but it needs Piper (`docker compose --profile phone up voice`) and downloads the speech
model. Run it after any change to `api/app/phone/`. Results: ADR 0011.

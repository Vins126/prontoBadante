# D4. Matching eval set and runner

**Lane** D · **Depends on** none for the cases, D3 to run them · **Wave** 1

## Goal
A small, honest benchmark of match quality, runnable on demand (not in CI), with results
committed to `eval/results.jsonl` and summarised in the README.

## Tasks
1. `eval/cases/*.yaml`: 15-20 hand-written cases. Each: a request (CareRequestIn shape), a pool
   of 6-10 caregivers (application shape), and the expected outcome: `must_include_top3`,
   `must_exclude`, optional `expected_first`. Cover: dementia + night, live-in with pets,
   language mismatch, diet (halal, diabetic), religious practices, intimate care preference,
   distance edge, empty result, prompt injection in free text, contradictory free text.
2. `eval/run_eval.py`: loads cases into a scratch DB schema, runs the pipeline with the
   configured model (`LLM_MODE=live`), computes hit@3, MRR, exclusion violations, and runs an
   offline **LLM judge** that counts claims in strengths/weaknesses not supported by the
   profiles (faithfulness). Appends one JSON line per run to `eval/results.jsonl` (model,
   prompt versions, weights version, metrics, cost, date).
3. `eval/README.md`: how to run, how to read metrics, table of the latest results.

## Files
`eval/**` only.

## Acceptance criteria
- [ ] Cases validate against the API schemas (a pytest in `eval/` that needs no LLM).
- [ ] Runner works with `LLM_MODE=replay` on at least one case (smoke test).
- [ ] Faithfulness judge prompt is versioned and logged in `llm_calls` with purpose `eval_judge`.
- [ ] No real personal data in cases.

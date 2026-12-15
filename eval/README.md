# Matching evals

Offline benchmark of match quality. Not run in CI (it calls the real LLM and costs money);
run it on demand after any prompt, model or weights change. Spec: `docs/specs/D4-eval-set.md`.

- `cases/`: hand-written synthetic cases with the expected outcome.
- `run_eval.py`: runs the pipeline on every case, computes hit@3, MRR, exclusion violations
  and faithfulness of the explanations (offline LLM judge).
- `results.jsonl`: one line per run (model, prompt versions, weights version, metrics, cost).

## Latest results

| Date | Model | Prompts | hit@3 | MRR | Violations | Faithfulness |
|---|---|---|---|---|---|---|
| - | - | - | - | - | - | - |

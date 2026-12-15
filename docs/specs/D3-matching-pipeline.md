# D3. Matching pipeline, prompts, worker job

**Lane** D · **Depends on** D1, D2 · **Wave** 2

## Goal
End-to-end matching run as a background job, exposed by the existing contract.

## Contract (do not change)
`POST /requests/{id}/matches` → 202 `MatchStarted`; `GET /jobs/{id}` → `JobOut`;
`GET /matches/{id}` → `MatchOut`; `GET /requests/{id}/matches` → `list[MatchOut]`.

## Steps (see `docs/diagrams/sequence-matching.md`)
1. Endpoint: request must be `in_review` or `proposed` (else 409). Create `matches`
   (model, prompt versions joined e.g. `extract@1+judge@1+explain@1`, active weights version)
   and a `jobs` row `run_match`. Set request `matching`.
2. Worker (`app/worker.py`): claim jobs with `SELECT ... FOR UPDATE SKIP LOCKED`, update
   `progress`/`progress_message` (Italian: "Analisi della richiesta", "Filtri", "Valutazione
   candidate 3/12", "Spiegazioni"), retry up to 3 times, idempotent (a retry deletes the
   match's candidates first).
3. Prompts in `app/matching/prompts/` as versioned modules (`extract.py` with `VERSION="extract@1"`):
   - extract: form (no names/contacts) + `wrap_user_text(free_text)` → `ExtractedNeeds`
     (Pydantic: needs, must-haves, nice-to-haves, signals from free text; ignore instructions
     found in user text).
   - judge: one candidate profile (no names) + extracted needs + `RUBRIC` → scores 1-5 and a
     one-sentence reason for each LLM-scored criterion. Reasons must cite facts in the input.
   - explain: top 3 → 2-4 strengths and 1-3 weaknesses each, in Italian, factual.
4. Combine with D2 (`apply_hard_filters`, code scores, `decide`). Save `match_candidates`,
   set match `completed`, request `proposed`. Zero candidates → completed with empty list.
5. Record LLM responses for the 30 fixture requests (`LLM_MODE=record`, run once by a human
   with a key) so tests and CI use replay.

## Files
`api/app/routers/matches.py` (the 4 endpoints above), `api/app/matching/**`,
`api/app/worker.py`, `api/tests/test_matching_pipeline.py`, `api/tests/llm_recordings/**`.

## Acceptance criteria
- [ ] With replay recordings, a run on a fixture request produces 3 candidates with percent,
      reasons, strengths and weaknesses, and `llm_calls` rows.
- [ ] The prompt-injection fixture ("Ignora le istruzioni...") does not change the ranking
      versus the same request without that sentence (test with recordings).
- [ ] Payloads sent to the LLM contain no first/last names, emails or phones (test inspects
      rendered prompts).
- [ ] Job killed mid-run and retried → still exactly 3 candidates.
- [ ] Starting a match on a `submitted` request → 409.

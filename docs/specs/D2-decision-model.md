# D2. Hard filters and decision model (pure code)

**Lane** D · **Depends on** none · **Wave** 1

## Context
Read `api/app/matching/criteria.py` (hard filters, soft criteria, rubric, default weights) and
`docs/diagrams/sequence-matching.md`. This task contains **no LLM code**: it is the
deterministic core and must reach ≥ 85% coverage.

## Goal
1. `app/matching/geo.py`: `haversine_km(lat1, lon1, lat2, lon2)` and a SQL expression for the
   same, used to pre-filter by distance in the DB.
2. `app/matching/filters.py`: `apply_hard_filters(request, caregivers) -> FilterResult`
   implementing every `HardFilter`, returning kept caregivers with `distance_km` and, for each
   excluded one, the list of failed filters (the operator UI will show "why not X").
   Condition skills mapping: `cognitive_support` need → `dementia` skill;
   `transfers` → `mobility`; `night_supervision` → `supervision`; document the table in code.
3. Code-scored criteria: `proximity_score(distance_km, max_km) -> 1..5`,
   `qualifications_score(qualifications) -> 1..5` (verified, not expired; UNI 11766/OSS/
   regional certificate weigh more), `intimate_care_score(pref, gender) -> 1..5`
   (no preference → 3 for everyone; never excludes).
4. `app/matching/pipeline.py::decide()`: percent = Σ w_c · (s_c − 1)/4 · 100, weights
   normalised, rounded to 2 decimals; sort by percent desc, then distance asc, then years in the needed skills desc (#72), then id;
   return top `TOP_K` with `percent` set.

## Files
`api/app/matching/geo.py`, `filters.py`, `scores.py` (new), `pipeline.py` (`decide` only),
`api/tests/test_matching_*.py`.

## Acceptance criteria (Hypothesis where marked)
- [ ] (H) No caregiver beyond their `max_distance_km` is ever kept.
- [ ] (H) `decide` output percent ∈ [0, 100]; all-5 → 100, all-1 → 0.
- [ ] (H) Increasing one criterion score never lowers that candidate's percent.
- [ ] (H) Result is independent of the input order.
- [ ] Pets at home + `ok_with_pets=false` → excluded with reason `pets`.
- [ ] Every `HardFilter` has a positive and a negative unit test.
- [ ] Coverage of `app/matching` ≥ 85%: `uv run pytest --cov=app/matching tests/test_matching_*`.

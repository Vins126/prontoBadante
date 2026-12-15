# E4. Admin dashboard, scoring weights, LLM costs

**Lane** E · **Depends on** E1 · **Wave** 2

## Contract (do not change)
`GET /admin/weights` → `WeightsOut` (active version), `PUT /admin/weights` `WeightsIn` →
new version (weights ≥ 0, keys = all `SoftCriterion`, sum = 1 ± 0.001, else 422),
`GET /admin/dashboard` → `DashboardOut`, `GET /admin/llm-calls` → `Page[LlmCallOut]`.

## Frontend `/admin`
- KPI tiles: caregivers by status, requests by status, matches in the last 30 days, acceptance
  rate, LLM cost (last 30 days), average match latency.
- Weights editor: sliders per criterion with Italian labels and a short explanation, live sum,
  "Salva nuova versione" (shows the version number), history of versions.
- LLM calls table: date, purpose, model, prompt version, tokens, cost, latency, success.

## Files
`api/app/routers/admin.py` (these 4 endpoints only), `api/app/admin/` (new),
`api/tests/test_admin_dashboard.py`, `web/src/app/admin/**` (not `layout.tsx`),
`web/src/components/admin/**`.

## Acceptance criteria
- [ ] New weights create version N+1 and deactivate N; old matches keep their version.
- [ ] Invalid weights → 422 with an Italian-friendly message shown in the UI.
- [ ] Dashboard numbers are correct on the seeded fixtures (test with known counts).

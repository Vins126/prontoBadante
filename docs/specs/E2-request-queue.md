# E2. Operator request queue

**Lane** E · **Depends on** E1 · **Wave** 2

## Goal
Backend + frontend for the operator's list of care requests and request detail.

## Contract (do not change)
`GET /requests?status&group&q&page&size` → `CareRequestQueue` (oldest `submitted` first, counts by
group, audit `request.listed`; changed in #84),
`GET /requests/{id}` → `CareRequestOut` (writes audit `request.viewed`: health data),
`POST /requests/{id}/consent-confirmation` → `CareRequestSummary` (`submitted` → `in_review`,
sets `consent_confirmed_at/by`, assigns the operator; other states → 409).

## Frontend
- `/operatore`: groups by next action with counts, search by name or municipality, one row per
  request with the family, the need, its age and the next action (#84). "Vuole una telefonata"
  badge when `prefers_phone_call`.
- `/operatore/richieste/[id]`: summary of needs in plain Italian ("punti salienti"),
  schedule, preferences, free text in a quoted box, consent block with "Confermo il consenso
  raccolto al telefono" button, "Trova badanti" button (calls D3 contract; disabled until
  `in_review`).

## Files
`api/app/routers/requests.py`, `api/tests/test_requests_queue.py`,
`web/src/app/operatore/page.tsx`, `web/src/app/operatore/richieste/**`,
`web/src/components/requests/**`.

## Acceptance criteria
- [ ] API: filters, pagination, 404, 409 on invalid consent transition, audit row on detail.
- [ ] UI: queue renders fixtures; consent button changes the status; tests with mocked API.

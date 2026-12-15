# Specs

One spec per issue. A spec is self-contained: an AI agent with this repo and nothing else
must be able to finish the task. Format: context, goal, contract, files, out of scope,
acceptance criteria, how to verify.

## Lanes and dependencies

| ID | Title | Depends on | Wave |
|---|---|---|---|
| A1 | Staff and caregiver login, sessions | - | 1 |
| A2 | TOTP two-factor for staff | A1 | 2 |
| A3 | Roles, audit log, admin user management | A1 | 2 |
| B1 | Caregiver application API | - | 1 |
| B2 | Caregiver review API for operators | - | 1 |
| B3 | Caregiver application web form | - | 1 |
| C1 | Family request API and magic link | - | 1 |
| C2 | Family session, OTP, status | C1 | 2 |
| C3 | Guided family form (web, accessible) | - | 1 |
| D1 | LLM client: OpenRouter, replay, logging | - | 1 |
| D2 | Hard filters and decision model | - | 1 |
| D3 | Matching pipeline, prompts, worker job | D1, D2 | 2 |
| D4 | Matching eval set and runner | - (cases), D3 (run) | 1 |
| E1 | Web shell, login pages, API client | - | 1 |
| E2 | Operator request queue | E1 | 2 |
| E3 | Match card: top 3, decision, send | E1 (D3 for live data) | 2 |
| E4 | Admin dashboard, weights, LLM costs | E1 | 2 |
| I1 | Day 4 integration: end-to-end MVP | all above | 3 |

Wave 1 tasks can start right now, in parallel, by different agents. Wave 2 starts when its
dependency is merged. Until A1 is merged, API tests authenticate with
`app.dependency_overrides[current_user]` (see `api/tests/conftest.py`, fixture `as_role`).

## Shared rules (apply to every spec)

- Read `AGENTS.md` first. Touch only the files listed in your spec.
- Keep the endpoint contract (path, method, schemas) exactly as in `api/openapi.json`.
  If it is wrong, stop and open a contract issue instead of changing it silently.
- Every acceptance criterion gets at least one test.
- Remove the `pending(...)` call of each endpoint you implement.

# I1. Day 4 integration: end-to-end MVP

**Depends on** all wave 1 and 2 specs · **Wave** 3

## Goal
The MVP scope of the design doc works end to end, locally, with synthetic data.

## Tasks
- Playwright E2E (`web/e2e/`), against `docker compose up` with `LLM_MODE=replay`:
  1. family fills the form → email in Mailpit → status page;
  2. caregiver applies → operator approves;
  3. operator logs in with TOTP → confirms consent → runs matching → sees top 3 →
     selects → sends email → records "accepted";
  4. admin changes weights → new version used by the next match.
- axe checks on family pages in the E2E.
- CI job `e2e` (compose in GitHub Actions).
- README: screenshots/GIF of the flow, update `docs/PROGRESS.md` and AGENTS.md status table.

## Acceptance criteria
- [ ] The 4 scenarios pass locally and in CI.
- [ ] `docker compose up --build` from a clean clone works with only `cp .env.example .env`.

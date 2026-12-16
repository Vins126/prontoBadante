# Progress log

Newest first. One entry per merged PR: date, PR, what changed, what was not verified.

## 2026-12-16: D3 matching pipeline (#14)
- `app/matching/service.py`: `create_match` (request must be `in_review`/`proposed`, else 409;
  match + `run_match` job; request -> `matching`) and `execute_match`: anonymised inputs ->
  extract -> hard filters (D2) -> judge (max 12 candidates, pre-ranked by code) -> `decide` ->
  explain top 3 -> save. The match row is committed before any LLM call; no LLM call inside a
  transaction; a retry deletes the match's candidates first.
- Prompts `extract@1`, `judge@1`, `explain@1` in `app/matching/prompts/`, Pydantic outputs.
- `app/matching/anonymise.py`: no names, contacts, birth dates, caregiver age or gender in
  prompts; free text scrubbed (known names, emails, phones) and wrapped with `wrap_user_text`.
- `app/worker.py`: `FOR UPDATE SKIP LOCKED`, Italian progress messages, stale-lock reclaim,
  3 attempts with backoff, then match failed and request back to `in_review`.
- Endpoints: start match, job progress, match detail, matches of a request.
- `run_match(session, request_id)` in `pipeline.py` for the eval runner;
  `python -m app.matching.record` records real answers for the 30 synthetic requests.
- **Not verified:** no call to the real model yet: tests use a deterministic fake LLM. The
  replay recordings (spec step 5) need a run with a key. The eval runner's live mode will hit
  `DbCallLogger` writing to the public schema while matches live in its scratch schema.

## 2026-12-16: web dependencies and Node 26
- Node 22 -> 26 (LTS) in `web/Dockerfile`, CI and `@types/node`; Tailwind 4.3.3 -> 4.3.5.
- TypeScript stays on 5 until `eslint-config-next` accepts 7; Python stays on 3.12 (section 3 of
  AGENTS.md). Dependabot no longer proposes those two upgrades.

## 2026-12-16: second review of wave 1, API fixes
- Public forms answer 422, not 500, to NUL characters and to texts longer than their column.
- Day, night and hourly schedules need `start_time` too, different from `end_time`: without it
  the matching read them as "any hour".
- `/family/magic-link` sends the email after the 202 (its timing revealed who has a request).
- LLM client: `Retry-After` capped at 60 s; invalid output is logged without its values.
- The API refuses to start with the public `SECRET_KEY` when `APP_ENV=production`.
- **Not verified:** real SMTP server and real OpenRouter replies.

## 2026-12-15: E1 web shell, login pages, API client (#10)
- Configured shadcn/ui (Radix + Tailwind v4) preserving `--brand` (`#0b6e4f`), 18px base typography,
  and `:focus-visible` outlines; added Button, Input, Label, Card, Table, Badge, Dialog, Sonner.
- Implemented `/login` with email/password (`POST /auth/login`), 6-digit TOTP verification
  (`POST /auth/totp/verify`), first-time TOTP QR setup (`POST /auth/totp/setup` + `qrcode`),
  keyboard-only accessibility, explicit labels, and Italian error messages.
- Implemented staff layouts (`operatore/layout.tsx`, `admin/layout.tsx`) and `StaffShell` with
  `GET /auth/me` top bar (name + role badge), role-aware nav (Richieste, Badanti, Admin for admins),
  logout (`POST /auth/logout`), and 401 redirect to `/login`.
- Added API client helpers (`web/src/lib/api/errors.ts`, `useApi`, `useApiMutation`) and 23 Vitest
  unit/component tests (mocking `fetch`).
- **Not verified:** live login/TOTP/session cookie flow against a running API (A1/A2 not yet merged);
  visual rendering and screen-reader walkthrough in a real browser.

## 2026-12-15: D1 LLM client (#7)
- `app/llm/`: `OpenRouterClient` (OpenAI-compatible, JSON output validated with Pydantic,
  up to 2 re-asks on invalid output, backoff on network errors/429/5xx honouring
  `Retry-After`), `ReplayClient` and `RecordingClient` (recordings in
  `api/tests/llm_recordings/`), `get_llm_client()` by `LLM_MODE`, `wrap_user_text()`.
- Every HTTP attempt is logged in `llm_calls` by `DbCallLogger` in its own transaction.
- `httpx` moved to runtime dependencies; default model slug `meta/muse-ember-1.1:free`.
- **Not verified:** no call to the real OpenRouter API (all tests use `httpx.MockTransport`);
  whether Muse Ember honours `response_format: json_object` and returns `usage.cost`.

## 2026-12-15: day 1, contracts and skeleton
- Monorepo skeleton: `api/` (FastAPI, SQLAlchemy, Alembic, uv), `web/` (Next.js 16,
  Tailwind 4), `eval/`, `docs/`, `infra/`, `fixtures/`.
- DB schema: 16 tables, migrations `0001` (schema) and `0002` (default weights), tested up,
  down and up again on PostgreSQL 16; `alembic check` clean.
- API contract: all MVP endpoints in `api/openapi.json`; unimplemented ones answer 501 with the
  spec to follow. Implemented: `/health`, `/reference/skills`, `/reference/municipalities`.
- Synthetic data: 200 caregivers, 30 requests (seed 42), 40 Emilia-Romagna municipalities.
- Web: home page, placeholder pages per area, typed API client generated from OpenAPI.
- CI: API (ruff, mypy, pytest with Postgres, OpenAPI drift), web (lint, prettier, tsc,
  vitest, build, generated types drift), security (gitleaks, Semgrep, Trivy). Dependabot.
- Docs: AGENTS.md, 6 diagrams, ADRs 0001-0005, 18 specs.
- **Not verified:** `docker compose up` end to end (no Docker daemon in the build
  environment; images and compose written but not run); municipality coordinates are
  approximate centroids typed by hand, to be replaced by the full ISTAT dataset.

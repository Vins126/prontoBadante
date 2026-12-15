# Progress log

Newest first. One entry per merged PR: date, PR, what changed, what was not verified.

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

# Progress log

Newest first. One entry per merged PR: date, PR, what changed, what was not verified.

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

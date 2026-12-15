# Progress log

Newest first. One entry per merged PR: date, PR, what changed, what was not verified.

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

# AGENTS.md: how to work on prontoBadante

This file is for every AI agent (Claude, ChatGPT, Muse Ember, Codex, Copilot...) and every human
working on the repo. `CLAUDE.md` imports it. Read it in full before your first change.

## 1. What we are building

prontoBadante matches **certified caregivers** (badanti) with **elderly people** who need care.
A family fills in a guided form; the system proposes the **top 3** caregivers with a
compatibility percentage, strengths **and** weaknesses; an **operator** decides and sends the
outcome. Four areas in one web app: family, caregiver, operator, admin.

> The AI proposes, the code decides, the operator confirms.

Full design (Italian): [docs/design.md](docs/design.md). Diagrams: [docs/diagrams/](docs/diagrams/).

## 2. Status

| Area | Status | Spec |
|---|---|---|
| Skeleton, DB schema, OpenAPI contract, synthetic data, CI | done | - |
| Auth: login, TOTP 2FA, roles, audit | done | A1-A3 |
| Caregivers: application, operator review, web form, own page | done | B1-B3, #88 |
| Families: form API, magic link, guided web form | done | C1-C3, #105 |
| Street search on our own map server | done | ADR 0007 |
| Matching: LLM client, filters + decision model, pipeline | done | D1-D3 |
| Matching evals: cases and runner | done, first live runs on 2026-12-24 (#93) | D4 |
| Alternatives when nobody matches | done | J1 |
| Operator and admin web | done | E1-E4 |
| End-to-end MVP: Playwright scenarios, e2e CI job | done | I1 |
| Production stack, encrypted backups, releases, alerts | done, not on a real server yet | #94, #95 |
| Erasure after 12 / 6 months (`api/app/retention.py`) | done | #67 |
| Data copy and erasure on request (`api/app/personal_data/`) | done | #96 |
| Voice assistant on the phone, simulated in the browser | done, no real number | #112, ADR 0011 |
| Demo without a key: any request is matched | done | #168 |
| Everything else, in order | done | #115 |

Live progress: [docs/PROGRESS.md](docs/PROGRESS.md). Update it in every PR.

## 3. Decisions (do not reopen them in a PR; propose an ADR instead)

- Monorepo: `api/` (Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, uv),
  `web/` (Next.js 16, TypeScript, Tailwind), `eval/`, `docs/`, `infra/`, `fixtures/`.
- PostgreSQL only: jobs in a `jobs` table (no Redis), distances computed in code (no
  PostGIS) from the street address, or from the ISTAT municipality centroid without one.
- Street search: our own Photon server behind `api/app/geocoding.py`, never a public geocoder
  (ADR 0007). Addresses never go in API URLs, logs or prompts.
- LLM: Muse Ember 1.1 via OpenRouter behind `api/app/llm/`; model = one string in `.env`
  (ADR 0002, 0006). The only non open-source component, declared and isolated.
- Auth written in the API: argon2, TOTP (pyotp) for staff, signed magic links for families.
- Decision model phase 1: explicit weighted MCDA, weights versioned and editable by admin.
- Proxy nginx + certbot; demo on Oracle Cloud Always Free (arm64).
- License Apache-2.0. Code, commits and docs in English (+ README.it.md); UI in Italian,
  the caregiver application also in four other languages (`web/src/lib/i18n/`).

## 4. Hard rules

**Data and law**
- Never commit real personal data. Only synthetic data (`fixtures/`, `example.org` emails,
  `+39 000` phones). If you need data, extend `api/app/synthetic/generate.py`.
- No field, filter or prompt may use **nationality, religion or ethnicity**
  (art. 10 D.Lgs. 276/2003). Use language, habits, and *respect for the recipient's religious
  practices* instead. Gender only as a soft preference for intimate care. A test enforces this.
- Store **needs, not diagnoses**. Send the LLM only what it needs: never names, surnames,
  emails, phones.
- Every view of health-related data by staff writes an `audit_logs` row.

**LLM**
- The code decides: the LLM extracts, scores 1-5 on the written rubric
  (`api/app/matching/criteria.py`) and explains. The percentage is computed by code.
- Every LLM output is parsed with a Pydantic schema; invalid output is retried, never used.
- Every call is logged in `llm_calls` (model, prompt version, tokens, cost, latency).
- Prompts are versioned (`name@N`); changing one means re-running `eval/`.
- User free text is passed as delimited data, never concatenated into instructions.
- No LLM calls inside DB transactions; jobs are idempotent.
- Tests and CI never call a real LLM: use `LLM_MODE=replay` (recorded responses).

**Contracts**
- Shared contracts: DB models + migrations, `api/openapi.json`, `web/src/lib/api/schema.d.ts`,
  `api/app/models/enums.py`, `api/app/matching/criteria.py`, `api/app/security.py`.
  Change them **only** in an issue that says so. Then regenerate:
  `cd api && uv run python scripts/export_openapi.py` and `cd web && npm run api:types`.
- Migrations are append-only: never edit a merged migration, add a new one.
- Endpoints that answer `501` are contracts waiting for their spec: implement them by
  replacing `pending(...)`, keeping path, method, input and output schemas.

**Git**
- One issue = one branch = one PR: `feat/<issue>-<slug>`, Conventional Commits, squash merge
  into protected `main`, CI green. No stacked PRs.
- Touch only the files listed in your spec. Need more? Say so in the PR or open an issue.

**Honesty**
- Nothing is "done" without a test that exercises it for real.
- Every PR states what was **not** verified.
- Don't weaken, skip or delete a test to make CI green.

## 5. Commands

```bash
cp .env.example .env
docker compose up --build              # db, migrate+seed, api :8000, worker, web :3000, mailpit :8025

# API
cd api
uv sync
uv run alembic upgrade head
uv run python -m app.synthetic.generate --seed 42 --load   # only into an empty database
uv run python -m app.synthetic.generate --seed 42 --reset  # WIPES the database, 2FA included
uv run uvicorn app.main:app --reload   # http://localhost:8000/docs
uv run pytest                          # DB tests need DATABASE_URL; they use <database>_test
uv run ruff check . && uv run ruff format . && uv run mypy app
uv run python -m app.municipalities    # load/refresh the ISTAT list only, no demo data
uv run python scripts/export_openapi.py

# Web
cd web
npm ci
npm run dev                            # http://localhost:3000; other port: set WEB_PORT in .env and add `-- -p <port>`
npm run lint && npm run typecheck && npm test && npm run build
npm run api:types                      # after any API contract change

# End-to-end, against the running stack (docker compose up --build) with fresh demo data (--reset)
npx playwright install chromium        # once
npm run e2e
```

Demo staff accounts after seeding: `admin@example.org`, `operatore@example.org`,
password `DEMO_PASSWORD` from `.env`.

## 6. Where things are

```
api/app/models/        ORM models (contract) + enums.py (closed vocabularies)
api/app/schemas/       Pydantic request/response models (the OpenAPI contract)
api/app/routers/       one router per area; 501 stubs point to their spec
api/app/security.py    auth dependencies (contract); override them in tests
api/app/matching/      criteria.py (rubric + weights), pipeline.py (step signatures)
api/app/llm/           the only code that talks to an LLM
api/app/synthetic/     fake data generator + loader
api/migrations/        Alembic, append-only
web/src/app/           routes: (famiglia)/richiesta, (badante)/candidatura, login, operatore, admin
web/src/lib/api/       typed client; schema.d.ts is GENERATED
eval/                  matching eval cases and runner
docs/specs/            one spec per issue: read yours before starting
docs/diagrams/         Mermaid diagrams (GitHub renders them)
docs/adr/              architecture decision records
```

## 7. How to pick up a task

1. Open the issue, then its spec in `docs/specs/`. The spec wins over your assumptions.
2. Read the diagrams it links. Check `docs/PROGRESS.md` for what changed recently.
3. Branch, implement inside the listed files, add tests for each acceptance criterion.
4. Run the commands in section 5 for the parts you touched.
5. Open a PR with the template; list what you did not verify.

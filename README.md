<div align="center">

# prontoBadante

**Matching certified caregivers with elderly people who need care, with AI that explains
itself and a human who decides.**

[![CI](https://github.com/Vins126/prontoBadante/actions/workflows/ci.yml/badge.svg)](https://github.com/Vins126/prontoBadante/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB)
![Next.js 16](https://img.shields.io/badge/Next.js-16-000000)

[Italiano](README.it.md) · [Design](docs/design.md) · [Diagrams](docs/diagrams/) ·
[API contract](api/openapi.json) · [Progress](docs/PROGRESS.md)

</div>

> Status: **MVP complete** (internship project, December 2026): the four flows below run end
> to end and are tested in the browser on every pull request. **Not for real personal data yet**:
> see [what is missing](#privacy-and-fairness-by-design). No online demo yet.

## What it does

1. A **family** fills in a guided form: one question per screen, large text, and can ask to
   be contacted by phone.
2. **Caregivers** apply with their qualifications, skills, languages and availability
   (live-in, day, night, hourly); an operator verifies them in person.
3. For each request the system proposes the **top 3 caregivers**, each with a compatibility
   percentage, per-criterion scores, **strengths and weaknesses**.
4. An **operator** chooses; the caregiver says yes or no from an emailed link or on the phone, and
   only then the family receives the proposal. Outcomes and a 30-day follow-up
   are tracked to measure match quality.

## Screenshots

The operator runs the match on a request and gets the top 3 caregivers (synthetic data,
answers recorded from the real model):

![The operator runs a match and reviews the three proposals](docs/screenshots/match.gif)

| Match card: scores, strengths and weaknesses | Family form on a phone |
| --- | --- |
| [![Match card](docs/screenshots/match-card.png)](docs/screenshots/match-card.png) | [![Family form](docs/screenshots/family-form-mobile.png)](docs/screenshots/family-form-mobile.png) |
| **Operator queue** | **Admin dashboard and criteria weights** |
| [![Operator queue](docs/screenshots/operator-queue.png)](docs/screenshots/operator-queue.png) | [![Admin dashboard](docs/screenshots/admin-dashboard.png)](docs/screenshots/admin-dashboard.png) |

## How the matching works

```mermaid
flowchart LR
  F[Family form] --> X[1. Extract<br/>LLM, validated schema]
  X --> H[2. Hard filters<br/>code]
  H --> J[3. Judge soft criteria 1-5<br/>LLM on a fixed rubric]
  J --> D[4. Decision model<br/>code: weighted %, top 3]
  D --> E[5. Explain<br/>LLM: strengths and weaknesses]
  E --> O[6. Operator decides<br/>human]
```

**The AI proposes, the code decides, the operator confirms.** The percentage is computed by a
transparent, versioned multi-criteria model, never by the LLM; every LLM output is validated
against a schema; every call is logged with model, prompt version, tokens and cost; user free
text is treated as data, never as instructions. An [offline eval set](eval/) of 17 invented
cases measures quality on the real model: in three runs the expected caregiver came first 46 times out
of 48, and 92% of the claims in the explanations were supported by the data, according to the same
model used as judge ([table, failures and limits](eval/README.md#latest-results)).

## Privacy and fairness by design

- **No nationality, religion or ethnicity** anywhere in the data or the scoring (Italian law,
  art. 10 D.Lgs. 276/2003), enforced by a test. Languages, habits and respect for the
  recipient's own practices instead.
- **Needs, not diagnoses.** No names or contacts are ever sent to the LLM.
- Designed with the AI Act in mind (Annex III, employment): a human decides, matches keep model,
  prompt and weights versions, design choices are documented.
- [Fairness check](docs/fairness.md) by gender and age band, on synthetic data, with its limits.
- GDPR, in place: explicit consent confirmed by an operator, cancellation and consent withdrawal
  by the family before the search starts, automatic erasure 12 months after a request is closed and
  6 months after an application is rejected, copy and erasure of a person's data by an admin, audit log, [draft DPIA](docs/dpia.md).
- GDPR, **planned**: an LLM provider with a GDPR
  agreement or a self-hosted model.
- Security: argon2, TOTP 2FA for staff, signed magic links for families, gitleaks, Semgrep,
  Trivy and Dependabot in CI.
- The repository contains **only synthetic data**.

## Quick start

```bash
cp .env.example .env
docker compose up --build
```

| Service | URL |
|---|---|
| Web app | http://localhost:3000 |
| API docs (OpenAPI) | http://localhost:8000/docs |
| Mailpit (emails sent by the app) | http://localhost:8025 |

Port 3000 already taken? Set `WEB_PORT` in `.env` before starting. No key is
needed: the synthetic requests use answers recorded from the real model, a request you type
yourself is judged by fixed rules and the page says so. For the real model on every request, set
`LLM_MODE=live` and an OpenRouter key.

Restarting keeps everything: staff accounts with their 2FA, requests, caregivers, emails. To start
over with the demo data only (this **deletes** what you entered):

```bash
docker compose run --rm migrate python -m app.synthetic.generate --seed 42 --reset --no-fixtures
```

Development without Docker, tests and conventions: see [AGENTS.md](AGENTS.md).

## Architecture

Modular monolith in one `docker compose`. It runs on a laptop, or on one small server
with HTTPS and encrypted backups ([infra](infra/README.md)). It is not online yet.

| Layer | Choice |
|---|---|
| API | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, uv |
| Database and jobs | PostgreSQL 16 (job queue with `SKIP LOCKED`, no Redis) |
| LLM | Muse Ember 1.1 via OpenRouter, behind a swappable OpenAI-compatible client |
| Web | Next.js 16, TypeScript, Tailwind CSS 4, typed client generated from OpenAPI |
| Quality | ruff, mypy (strict), pytest + Hypothesis, Vitest, Playwright, axe |
| CI | GitHub Actions |
| Ops (planned) | GHCR, nginx + certbot, Uptime Kuma |

More: [C4 and deployment](docs/diagrams/c4.md), [ER model](docs/diagrams/er.md),
[state machines](docs/diagrams/states.md), [matching sequence](docs/diagrams/sequence-matching.md),
[ADRs](docs/adr/).

## Repository layout

```
api/        FastAPI service, models, migrations, tests, OpenAPI contract
web/        Next.js app: family, caregiver, operator and admin areas
eval/       matching eval cases and runner
fixtures/   synthetic data (seeded, reproducible)
docs/       design, diagrams, ADRs, specs, draft DPIA, progress log
infra/      production stack, backups and map server
```

## How this project is built

Work is split into small specs (`docs/specs/`) with explicit contracts, so several AI coding
agents and humans can work in parallel without conflicts. [AGENTS.md](AGENTS.md) holds the
rules every contributor (human or AI) follows.

## License

[Apache-2.0](LICENSE). Built by [Vins126](https://github.com/Vins126) during an internship.

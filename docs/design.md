# prontoBadante: design summary

English summary of the design document approved on 15 December 2026 (the full document is in
Italian). Decisions here are binding for all contributors; see also [adr/](adr/).

## Problem
Families looking for a caregiver (badante) for an elderly relative rely on word of mouth and
agencies with opaque criteria. prontoBadante keeps an archive of **certified caregivers** and
proposes the best matches for each request, explaining strengths **and** weaknesses, while a
human operator stays in charge.

## Users and areas

| Area | Who | Access | Does |
|---|---|---|---|
| Family | elderly person or relative | personal email link, no password; OTP for sensitive data | guided form, one question per screen, "call me instead", request status |
| Caregiver | family assistant | account + password | application (profile, qualifications, skills, availability), updates availability |
| Operator | staff | account + TOTP | request queue, top 3 with %, decision, sends outcome, reviews applications |
| Admin | supervisor | account + TOTP | operator accounts, scoring weights, dashboard, audit, data export/erasure |

## Data model highlights
- "Certified" = a generic list of qualifications (type, issuer, date, expiry, verified by an
  operator): regional family-assistant certificate, OSS, regional/municipal registers,
  UNI 11766, first aid, other.
- Skills from the national guidelines (D.I. 19/09/2025) plus care conditions; indicative
  CCNL level (CS, DS).
- **Needs, not diagnoses.** No nationality, religion or ethnicity (art. 10 D.Lgs. 276/2003):
  language, habits (cooking, diet) and respect for the recipient's religious practices instead.
  Gender only as a preference for intimate care.
- Distances from the street address when given, otherwise from the ISTAT municipality centroid
  (ADR 0007). Only staff see addresses.
- Money and contracts: phase 2.

## Matching pipeline
1. **Extract** (LLM): form + free text → structured needs (validated schema).
2. **Hard filters** (code): zone, schedule, period, live-in, pets, smoking, driver, conditions.
3. **Judge** (LLM): soft criteria scored 1-5 on a fixed rubric, each with a reason.
4. **Decision model** (code): weighted MCDA → percentage, top 3. Weights versioned, set by admin.
5. **Explain** (LLM): strengths and weaknesses of the top 3.
6. **Operator** decides, annotates, sends the outcome.

Phase 2: learning-to-rank (e.g. LightGBM) trained on real outcomes (family acceptance,
30-day follow-up), compared on the same cases before replacing the explicit model.

LLM: Muse Ember 1.1 via OpenRouter (paid endpoint, ADR 0006), behind a replaceable layer
(model = one `.env` string),
synthetic data only until a self-hosted model or an EU provider with a GDPR agreement.

## Privacy, GDPR, AI Act
Designed as if handling real data: health data of vulnerable people and automated evaluation
of workers (AI Act Annex III, employment: obligations from 2 December 2027 after the Digital
Omnibus). Human oversight, decision logs, model documentation, bias and accuracy tests.
DPIA in [dpia.md](dpia.md); explicit consent (form declaration + operator confirmation);
retention 12 months for requests, 6 months for rejected applications; export and erasure
from the admin panel; argon2, TOTP, audit, encryption at rest, prompt-injection defences,
gitleaks/Semgrep/Trivy/Dependabot in CI. This is the target: the DPIA says what exists today.

## Stack
Modular monolith in docker compose: FastAPI + PostgreSQL (data, jobs, audit, LLM log) +
worker + Next.js + Mailpit; nginx + certbot in production on Oracle Cloud Always Free (arm64).

## Plan
Day 1 contracts (this skeleton) → days 2-3 five parallel lanes (A auth, B caregivers,
C families, D matching, E operator/admin web) → day 4 MVP integration → days 5-10 deploy,
follow-up, retention, DPIA, evals report, tests with 2-3 real elderly users, README with GIF.

**MVP scope (day 4):** staff login with 2FA, caregiver application and approval, family form
with personal link, full matching with top 3, operator match card, outcome by email, essential
dashboard, all local with synthetic data.

# B1. Caregiver application API

**Lane** B · **Depends on** none · **Wave** 1

## Context
Caregivers sign up through a public form (B3). The fixture file `fixtures/caregivers.json`
contains 200 valid `CaregiverApplicationIn` payloads under `application`: use them in tests.
`app/synthetic/load.py::caregiver_from_application` already maps the schema to ORM objects:
reuse it (move it to `app/caregivers/service.py` and import it back in `load.py`).

## Contract (do not change)
- `POST /caregivers/applications` `CaregiverApplicationIn` → 201 `CaregiverSummary`.
- `GET /caregivers/me` (`CaregiverUser`) → `CaregiverOut`.
- `PUT /caregivers/me/availabilities` `list[AvailabilityIn]` → the saved list.

## Rules
- `privacy_accepted` must be true (422 otherwise). Email unique among users → 409.
- Create `users` row (role `caregiver`, argon2) + `caregivers` row (status `candidate`).
- Validate: `municipality_code` exists (422), `end_time` given iff not live-in,
  `available_until >= available_from`, `max_weeks >= min_weeks`, age ≥ 18.
- No nationality/religion/ethnicity: the schema forbids extra fields (`extra="forbid"`).
- Audit `caregiver.applied`.

## Files
`api/app/routers/caregivers.py` (the 3 endpoints above), `api/app/caregivers/` (new),
`api/app/synthetic/load.py` (import change only), `api/tests/test_caregiver_application.py`.

## Out of scope
Operator review (B2), web form (B3), document upload (phase 2).

## Acceptance criteria
- [ ] Every application in `fixtures/caregivers.json` is accepted (parametrised test on 20).
- [ ] Missing privacy, unknown municipality, minor, duplicate email → 422/422/422/409.
- [ ] An extra field like `nationality` → 422.
- [ ] Caregiver can read own profile and replace availabilities; another caregiver cannot.

## Verify
`DATABASE_URL=... uv run pytest tests/test_caregiver_application.py`

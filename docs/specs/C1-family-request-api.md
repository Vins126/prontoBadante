# C1. Family request API and magic link

**Lane** C · **Depends on** none · **Wave** 1

## Context
`fixtures/requests.json` holds 30 valid `CareRequestIn` payloads (one contains a
prompt-injection sentence on purpose). `app/synthetic/load.py::request_from_form` maps the
schema to ORM: move it to `app/families/service.py` and import it back in `load.py`.

## Contract (do not change)
- `POST /family/requests` `CareRequestIn` → 201 `CareRequestCreated`.
- `POST /family/magic-link` `MagicLinkIn` → 202 always (no user enumeration).

## Rules
- `consent_health_data` must be true (422). Save `consent_declared_at=now`, status `submitted`.
- `municipality_code` must exist (422). `end_time` iff not live-in. `private_room_available`
  required for live-in. Period end ≥ start.
- Magic link: `{WEB_BASE_URL}/richiesta/stato?token=...`, token signed with `SECRET_KEY`
  (purpose `family`, request id, 7-day expiry). Put token helpers in `app/families/tokens.py`;
  C2 verifies them. Send with `app/mail.py::send_email` (Mailpit in dev). Email in Italian,
  plain text, no health data in the email.
- Resend: if the email has an open request, send a new link; else do nothing. Always 202.
- Rate limit `/family/requests` and `/family/magic-link` per IP (10/hour).
- Audit `request.submitted` (actor_kind `family`).

## Files
`api/app/routers/family.py` (these 2 endpoints), `api/app/families/` (new),
`api/app/synthetic/load.py` (import change), `api/tests/test_family_request.py`.

## Acceptance criteria
- [ ] Every request in `fixtures/requests.json` is accepted (parametrised on 10).
- [ ] Missing consent / unknown municipality / live-in without room info → 422.
- [ ] An email is sent with a link whose token decodes to the new request id (mock SMTP).
- [ ] `/family/magic-link` returns 202 for unknown emails and sends nothing.

## Verify
`DATABASE_URL=... uv run pytest tests/test_family_request.py`

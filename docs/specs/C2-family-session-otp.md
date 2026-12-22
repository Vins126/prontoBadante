# C2. Family session, OTP and status page API

**Lane** C · **Depends on** C1 (token helpers) · **Wave** 2

## Contract (do not change)
- `POST /family/session` `FamilySessionIn` → 204 + cookie `pb_family` (HttpOnly, 7 days like
  the link; 2 h once an OTP is verified, #117).
- `GET /family/request` → `FamilyRequestView` (status + Italian label only).
- `POST /family/otp` → 202, `POST /family/otp/verify` `OtpVerifyIn` → 204.
- Implement `app/security.py::current_family_request` (keep the name).

## Rules
- The magic-link token is reusable until expiry (elderly users click twice), the cookie is not
  transferable between requests.
- OTP: 6 digits, 10 min, 5 attempts, stored hashed. MVP: "SMS" is simulated by logging and by
  an email to Mailpit; keep an `OtpSender` protocol so a real SMS provider can be plugged in.
- Data beyond the status (e.g. the proposed caregiver after `outcome_sent`) requires a verified
  OTP in the session: not exposed in the MVP contract yet; just set the session flag.
- Status labels: same Italian strings as `web/src/lib/labels.ts`.

## Files
`api/app/routers/family.py` (these 4 endpoints), `api/app/families/`, `api/app/security.py`
(`current_family_request` only), `api/tests/test_family_session.py`.

## Acceptance criteria
- [ ] Valid token → cookie → status visible; expired/tampered token → 401.
- [ ] Cookie of request A cannot read request B.
- [ ] OTP wrong 5 times → locked; correct within 10 min → 204.

## Verify
`DATABASE_URL=... uv run pytest tests/test_family_session.py`

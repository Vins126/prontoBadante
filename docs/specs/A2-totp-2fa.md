# A2. TOTP two-factor authentication for staff

**Lane** A · **Depends on** A1 · **Wave** 2

## Context
Admins and operators see health-related data: 2FA is mandatory (design doc, security).

## Contract (do not change)
- `POST /auth/totp/setup` (staff, logged in) → `TotpSetupOut { otpauth_uri }`.
- `POST /auth/totp/verify` `TotpVerifyIn` → 204 + session cookie.
- `POST /auth/login` for staff returns `requires_totp=true` + `challenge_token`.

## Implementation notes
- `pyotp`, 30 s step, `valid_window=1`. Secret stored encrypted in
  `users.totp_secret_encrypted` (Fernet from `cryptography`, key derived from `SECRET_KEY`).
- First login of a staff user without TOTP: allow only `/auth/totp/setup` + verify
  (session flagged `totp_pending`), everything else 403 until enabled.
- Remembered browser (#117): with `remember_device` in `TotpVerifyIn` the browser gets a signed
  `pb_device_<user>` cookie and for 30 days its logins need only the password. Changing password
  or authenticator app forgets every browser. Audit: `auth.device_remembered`, and
  `auth.login` with outcome `trusted_device`.
- A code can be used only once (store last used time-step).
- 5 wrong codes → challenge invalidated.
- Audit rows: `auth.totp_enabled`, `auth.totp_failed`.

## Files
`api/app/routers/auth.py`, `api/app/auth/`, `api/app/security.py`, `api/tests/test_totp*.py`,
deps in `pyproject.toml`/`uv.lock`.

## Out of scope
Recovery codes (post-MVP), web pages (E1 builds the TOTP screen).

## Acceptance criteria
- [ ] Staff login → challenge; correct code → cookie; wrong code → 401.
- [ ] Reused code → 401. Challenge older than 5 min → 401.
- [ ] Staff without TOTP can reach only setup/verify.
- [ ] Secret is never returned except inside `otpauth_uri` at setup, never logged.

## Verify
`cd api && uv run pytest tests/test_totp*.py` (use `freezegun` or pass explicit times).

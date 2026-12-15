# A1. Staff and caregiver login, sessions

**Lane** A · **Depends on** none · **Wave** 1

## Context
Staff (admin, operator) and caregivers have accounts in `users` (argon2 hashes; demo users
are seeded by `app/synthetic/load.py`). Families never log in with a password (lane C).
All other lanes depend on `app/security.py::current_user`, today a stub raising 401.

## Goal
Real login with a secure session cookie, and a real `current_user` dependency.

## Contract (do not change)
- `POST /auth/login` `LoginIn` → `LoginOut`. Caregivers: session cookie set,
  `requires_totp=false`. Staff: `requires_totp=true` + `challenge_token` (signed, 5 min);
  **until A2 lands**, staff with `totp_enabled=false` get the cookie directly.
- `POST /auth/logout` → 204, clears cookie. `GET /auth/me` → `MeOut`.
- `app/security.py`: keep the names `current_user`, `require_role`, `StaffUser`,
  `AdminUser`, `CaregiverUser`.

## Implementation notes
- Password verify with `argon2-cffi` (already a dependency); rehash if parameters changed.
- Sessions: signed, server-verifiable token in an `HttpOnly; Secure; SameSite=Lax` cookie
  named `pb_session` (use `itsdangerous` or HMAC with `SECRET_KEY`), 8 h lifetime,
  includes user id and a session version so logout/password change can invalidate.
  If you need a `sessions` table, add it with a **new** migration.
- Same error and similar timing for unknown email and wrong password.
- Rate limit: 5 failed attempts per email per 15 min → 429.
- Update `last_login_at`. Write an `audit_logs` row `auth.login` (success and failure).
- CORS for `WEB_BASE_URL` with credentials (in `app/main.py`).

## Files
`api/app/routers/auth.py`, `api/app/security.py`, `api/app/auth/` (new), `api/app/main.py`
(CORS only), `api/app/config.py` (new settings only), `api/migrations/versions/` (new file
only if needed), `api/tests/test_auth*.py`, `pyproject.toml`/`uv.lock` (new deps).

## Out of scope
TOTP (A2), admin user management (A3), family sessions (C2), web pages (E1).

## Acceptance criteria
- [ ] Correct credentials → 200 and `pb_session` cookie with HttpOnly, SameSite=Lax.
- [ ] Wrong password and unknown email → identical 401 body.
- [ ] 6th failed attempt within 15 min → 429.
- [ ] `GET /auth/me` with cookie → `MeOut`; without → 401; after logout → 401.
- [ ] A tampered or expired cookie → 401.
- [ ] `require_role(Role.ADMIN)` rejects an operator with 403 (real cookie, no override).
- [ ] Inactive user cannot log in.

## Verify
`cd api && uv run pytest tests/test_auth*.py && uv run mypy app && uv run ruff check .`

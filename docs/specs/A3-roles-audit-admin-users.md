# A3. Roles, audit log, admin user management

**Lane** A · **Depends on** A1 · **Wave** 2

## Goal
Admins manage operator accounts and read the audit log; every lane has a one-line helper to
write audit entries.

## Contract (do not change)
`GET /admin/users` → `list[UserOut]`, `POST /admin/users` `UserCreateIn` → `UserOut` (201),
`GET /admin/audit?page&size` → `Page[AuditEntryOut]` (newest first). All `AdminUser`.

## Implementation notes
- `app/audit.py` (new): `def audit(session, actor: User | None, action: str, entity_type: str,
  entity_id: str | None, request: Request | None = None, **details) -> None`. Takes IP from the
  request. Never put health data or free text into `details`.
- Creating a user: argon2 hash, password policy ≥ 12 chars, duplicate email → 409.
- Admin cannot deactivate themselves (add `PATCH /admin/users/{id}` only via a contract issue;
  not required for the MVP).

## Files
`api/app/routers/admin.py` (users + audit endpoints only), `api/app/audit.py`,
`api/tests/test_admin_users.py`, `api/tests/test_audit.py`.

## Acceptance criteria
- [ ] Admin creates an operator, who can then log in.
- [ ] Duplicate email → 409. Operator calling these endpoints → 403.
- [ ] `audit()` writes a row; `/admin/audit` pages newest first.
- [ ] Creating a user writes `admin.user_created` (without the password).

## Verify
`cd api && uv run pytest tests/test_admin_users.py tests/test_audit.py`

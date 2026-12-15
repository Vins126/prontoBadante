# E1. Web shell, login pages, API client usage

**Lane** E · **Depends on** none (A1/A2 for the live login) · **Wave** 1

## Goal
The base everything in `operatore/` and `admin/` builds on.

## Tasks
- Install and configure shadcn/ui (`npx shadcn@latest init`, Tailwind v4), add Button, Input,
  Card, Table, Badge, Dialog, Toast. Keep the brand color (`--brand` in `globals.css`).
- `/login`: email + password → `POST /auth/login`; if `requires_totp`, a 6-digit code step
  → `POST /auth/totp/verify`; first-time setup shows the QR of `otpauth_uri` (`qrcode` lib)
  from `POST /auth/totp/setup`. Errors in Italian.
- Staff layout (`operatore/layout.tsx`, `admin/layout.tsx`): top bar with name and role from
  `GET /auth/me`, nav (Richieste, Badanti, Admin if admin), logout. Redirect to `/login` on 401.
- `web/src/lib/api/`: small helpers around `api` for error handling (problem `detail`) and a
  `useApi` pattern (or TanStack Query, your choice: document it in the PR).

## Files
`web/src/app/login/**`, `web/src/app/operatore/layout.tsx`, `web/src/app/admin/layout.tsx`,
`web/src/components/ui/**`, `web/src/components/staff/**`, `web/src/lib/**` (not
`schema.d.ts`), `web/package.json`, `web/package-lock.json`, `web/components.json`.

## Acceptance criteria
- [ ] Login flow works against the contract (mock `fetch` in tests).
- [ ] Staff pages redirect to `/login` when `/auth/me` is 401.
- [ ] Keyboard-only login possible; labels on every field.
- [ ] lint, typecheck, test, build green.

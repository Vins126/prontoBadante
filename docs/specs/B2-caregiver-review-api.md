# B2. Caregiver review API for operators

**Lane** B · **Depends on** none (uses `as_role` override until A1) · **Wave** 1

## Contract (do not change)
- `GET /caregivers?status&q&page&size` → `Page[CaregiverSummary]` (q matches first/last
  name, case-insensitive; default order newest first).
- `GET /caregivers/{id}` → `CaregiverOut` (audit `caregiver.viewed`).
- `POST /caregivers/{id}/review` `CaregiverReviewIn` → `CaregiverSummary`.
- `POST /caregivers/{id}/qualifications/{qid}/verify` → `QualificationOut`.

## Rules
- Allowed transitions: see `docs/diagrams/states.md` (caregiver). Others → 409.
- Approving (`active`) requires `ccnl_level` in the body and, since #79, a main qualification
  verified and not expired (`409` otherwise). Sets `reviewed_by/at`, `review_note`.
- Verify sets `verified_by/at`; verifying twice is idempotent.
- All endpoints `StaffUser`. Audit `caregiver.reviewed`, `qualification.verified`.

## Files
`api/app/routers/caregivers.py` (these 4 endpoints), `api/app/caregivers/` (shared with B1:
put your code in `review.py`), `api/tests/test_caregiver_review.py`.

## Acceptance criteria
- [ ] Filter by status and search work; pagination total is correct.
- [ ] candidate → active (with level) → suspended → active works; candidate → busy → 409.
- [ ] Approving without `ccnl_level` → 422.
- [ ] Unknown caregiver or qualification → 404; qualification of another caregiver → 404.

## Verify
`DATABASE_URL=... uv run pytest tests/test_caregiver_review.py`

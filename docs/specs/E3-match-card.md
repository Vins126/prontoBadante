# E3. Match card: top 3, decision, send outcome

**Lane** E · **Depends on** E1 (D3 for live data) · **Wave** 2

## Goal
The screen that shows why the system proposes these 3 caregivers and lets the operator decide.

## Contract (do not change)
`POST /matches/{id}/decision` `DecisionIn`, `POST /matches/{id}/send` `SendIn`,
`POST /matches/{id}/outcome` `OutcomeIn`, `POST /matches/{id}/follow-up` `FollowUpIn`,
all → `MatchOut`. Plus D3's `GET /matches/{id}`, `GET /jobs/{id}`.

## Backend rules
- Decision only on a `completed` match, candidate must belong to it (else 409/404).
- Send: `email` sends an Italian email to the requester via `app/mail.py` with the
  caregiver's first name, availability and the operator's note (no other caregivers' data);
  `phone` only records it. Request → `outcome_sent`.
- Outcome `accepted` → request `placed`, caregiver `busy`; `declined` → request `proposed`.
- Follow-up `ended` → caregiver back to `active`. Audit every step.

## Frontend `/operatore/richieste/[id]/match/[matchId]`
- While running: progress bar with `progress_message` (poll every 2 s).
- Three cards side by side (stacked on mobile): rank, **percent** (big), distance, criterion
  bars 1-5 with the reason on hover/focus, strengths (green) and weaknesses (amber), link to
  the caregiver profile. Notice: "Proposta generata con AI: verifica prima di inviare."
- Select + note → "Invia alla famiglia" (email/phone) → record answer.

## Files
`api/app/routers/matches.py` (the 4 endpoints above only), `api/app/matching/outcome.py`
(new), `api/tests/test_match_decision.py`, `web/src/app/operatore/richieste/[id]/match/**`,
`web/src/components/match/**`.

## Acceptance criteria
- [ ] State transitions exactly as `docs/diagrams/states.md`; invalid ones → 409.
- [ ] Email content contains no health data and no other candidates (test on rendered text).
- [ ] UI renders a recorded `MatchOut` fixture; criterion reasons reachable by keyboard.

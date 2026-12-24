# State machines

**Contract**: values are in `api/app/models/enums.py`. Transitions not drawn here are invalid
and must be rejected by the API with `409 Conflict`.

## Caregiver (`CaregiverStatus`)

```mermaid
stateDiagram-v2
  [*] --> candidate: applies (B1)
  candidate --> active: operator approves after in-person check (B2)
  candidate --> rejected: operator rejects (B2)
  active --> busy: placed live-in, or no hours left (E3, K14)
  busy --> active: placement ends, or she adds hours (E3, K14)
  active --> suspended: operator suspends (B2)
  suspended --> active: operator reactivates (B2)
  rejected --> [*]: erased after 6 months (retention job)
```

A placement for a few hours leaves her `active` (#99). Her commitments are the `placed` requests with
an accepted match: the filter `schedule_overlap` and every choice, sending and acceptance refuse a
request that meets them, with 30 minutes between two jobs. At the end only those hours are free again.

Only `active` caregivers can be matched (hard filter `status_active`). Becoming `active`, from
`candidate` or from `suspended`, needs a main qualification (regional family-assistant
certificate, OSS or UNI 11766) verified by an operator and not expired.

## Care request (`RequestStatus`)

```mermaid
stateDiagram-v2
  [*] --> submitted: family sends form + consent declaration (C1)
  submitted --> in_review: operator confirms consent at first contact (E2)
  in_review --> matching: operator starts matching (D3)
  matching --> proposed: match run completed (D3)
  matching --> in_review: match run failed, or nobody passed the filters
  proposed --> matching: operator re-runs
  proposed --> in_review: operator edits the request with the family (J1)
  proposed --> outcome_sent: operator sends proposal (E3)
  outcome_sent --> placed: operator records the yes (E3)
  outcome_sent --> proposed: family declines (its page or operator), operator picks another
  proposed --> closed: operator closes, with a reason (K2)
  outcome_sent --> closed: family declines and stops, operator closes (K2)
  placed --> closed: placement ends
  submitted --> cancelled: family or operator cancels (K2)
  in_review --> cancelled: family or operator cancels (K2)
  closed --> [*]: erased after 12 months, outcome kept anonymised
```

From its page the family answers after a one-time code (#105). A no takes effect at once; a yes only
sets `matches.family_accepted_at` and waits: the placement starts when the operator confirms it.

**Replacement** (#108): from a `placed` request, or one closed after a placement, the operator starts a
new request with a copy of the needs. It is `in_review` at once if the consent was confirmed less than
12 months ago and never withdrawn, `submitted` otherwise. The first request does not change. A
temporary one goes from `placed` to `closed` by itself, the night after its last day.

Withdrawing the consent on health data is a cancellation with its own reason. A request in
`matching` cannot be closed until the run ends, nor one `placed`: that ends with the follow-up.

**Erasure on request** (#96, admin only): a request must be `closed` or `cancelled`; a caregiver must
not be `busy`, have commitments or be in an open proposal. Families keep their old searches without her row.

## Match run (`MatchStatus`) and its decision

```mermaid
stateDiagram-v2
  [*] --> queued: POST /requests/{id}/matches
  queued --> running: worker picks the job
  running --> completed: top 3 saved
  running --> failed: error after retries
  failed --> [*]
  state completed {
    [*] --> undecided
    undecided --> decided: operator selects a candidate
    decided --> confirmed: caregiver says yes, by email link or phone (K3)
    decided --> undecided: caregiver says no, or operator changes choice
    confirmed --> undecided: operator changes choice
    confirmed --> sent: email / phone recorded
    sent --> answered: accepted / declined / no_answer
    answered --> followed_up: 30-day check
  }
```

The family hears a caregiver's name only after her yes (`409` otherwise). A caregiver chosen for a
request, until its family answers or it closes, cannot be chosen for another. Editing the request
cancels a yes not used yet: it was given to the old terms.

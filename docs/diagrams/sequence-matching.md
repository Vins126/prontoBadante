# Sequence: a matching run

```mermaid
sequenceDiagram
  autonumber
  actor Op as Operator
  participant W as web (Next.js)
  participant A as api (FastAPI)
  participant DB as PostgreSQL
  participant K as worker
  participant L as LLM (OpenRouter)

  Op->>W: "Trova badanti" on request R
  W->>A: POST /requests/R/matches
  A->>DB: INSERT matches(status=queued, weights_version=active) + jobs(run_match)
  A-->>W: 202 {match_id, job_id}
  loop every 2 s
    W->>A: GET /jobs/{job_id}
    A-->>W: progress %, message
  end
  K->>DB: SELECT job FOR UPDATE SKIP LOCKED
  K->>DB: load request (no names/contacts) and active caregivers
  K->>L: extract@N (form + free text as delimited data)
  L-->>K: JSON -> ExtractedNeeds (Pydantic, retry if invalid)
  K->>DB: INSERT llm_calls, UPDATE care_requests.extracted
  K->>K: hard filters (code) -> 10-20 candidates
  loop each candidate (batched)
    K->>L: judge@N (rubric, profiles)
    L-->>K: scores 1-5 + reasons (validated)
    K->>DB: INSERT llm_calls
  end
  K->>K: decide(): weighted percent, top 3 (code)
  K->>L: explain@N (top 3)
  L-->>K: strengths / weaknesses (validated)
  K->>DB: INSERT match_candidates, matches.status=completed, request.status=proposed (in_review if empty)
  W->>A: GET /matches/{match_id}
  A-->>W: top 3 with %, criterion scores, strengths, weaknesses
  Op->>W: selects candidate, asks the caregiver
  W->>A: POST /matches/{id}/decision, /caregiver-ask (or /caregiver-answer after a call)
  Note over W,A: the caregiver answers from her link: POST /proposal/view, /proposal/answer
  Op->>W: after her yes, sends the proposal to the family
  W->>A: POST /matches/{id}/send
  Note over W,A: the family answers from its page, after the code: GET /family/request/proposal, POST .../answer
  Op->>W: calls the family and confirms its yes (a no needs no confirmation)
  W->>A: POST /matches/{id}/outcome
```

No DB transaction is held open during LLM calls; the job can be retried from the start
(idempotent: a retry replaces the candidates of the same match).

# Activity diagrams: the four flows

## 1. Caregiver application

```mermaid
flowchart TD
  a1[Caregiver opens /candidatura] --> a2[Fills profile, languages, skills, qualifications, availability]
  a2 --> a3{Valid? privacy accepted?}
  a3 -- no --> a2
  a3 -- yes --> a4[Account + profile saved as candidate]
  a4 --> a5[Operator sees it in the review queue]
  a5 --> a6[In-person meeting, documents checked outside the system]
  a6 --> a7{Decision}
  a7 -- approve --> a8[active, CCNL level set, qualifications verified]
  a7 -- reject --> a9[rejected, note saved]
```

## 2. Family request

```mermaid
flowchart TD
  b1[Family opens /richiesta] --> b2[One question per screen: who, where, needs, when, preferences]
  b2 --> b3{Prefers a phone call?}
  b3 -- yes --> b4[Minimal contact form, operator calls]
  b3 -- no --> b5[Consent declaration for health data]
  b4 --> b5
  b5 --> b6[Request saved: submitted]
  b6 --> b7[Email with personal signed link]
  b7 --> b8[Operator calls, confirms consent: in_review]
```

## 3. Matching

```mermaid
flowchart TD
  c1[Operator clicks Trova badanti] --> c2[Job queued, progress visible]
  c2 --> c3[LLM extracts structured needs from form + free text]
  c3 --> c4[Code applies hard filters: status, distance, schedule, period, pets, smoking, driver, conditions]
  c4 --> c5{Candidates left?}
  c5 -- none --> c6[Completed with zero candidates, operator informed]
  c5 -- yes --> c7[LLM judge scores soft criteria 1-5 with reasons]
  c7 --> c8[Code computes weighted percent, keeps top 3]
  c8 --> c9[LLM writes strengths and weaknesses]
  c9 --> c10[Saved: proposed]
```

## 4. Outcome and follow-up

```mermaid
flowchart TD
  d1[Operator reviews top 3] --> d2[Selects one, adds a note]
  d2 --> d3{Channel}
  d3 -- email --> d4[Email sent to the family]
  d3 -- phone --> d5[Operator calls, records it]
  d4 --> d6{Family answer}
  d5 --> d6
  d6 -- accepted --> d7[placed, caregiver busy]
  d6 -- declined --> d1
  d7 --> d8[30 days later: follow-up going_well / issues / ended]
  d8 --> d9[Outcomes feed match quality metrics and phase-2 learning-to-rank]
```

# Data Protection Impact Assessment (DPIA)

Status: **draft of 22 December 2026**, written by the project team and not reviewed by a lawyer or
a data protection officer. It describes the system as it is in the code today, on synthetic data
only. It follows art. 35(7) GDPR. Points marked **[legal check]** need a professional before any
real personal data is processed.

**Conclusion so far: the system must not process real personal data yet.** Section 6 lists what
has to change first.

## 1. Why a DPIA is needed

The processing combines health-related data, vulnerable people (elderly people, and workers with
respect to who places them), evaluation and ranking of people, and a new technology (an LLM).
These are among the criteria that make a high risk likely under art. 35 GDPR.
**[legal check]** compare with the Garante's list of processing that needs a DPIA (decision no.
467 of 11 October 2018).

## 2. Description of the processing

**Purpose.** Help an operator propose certified caregivers to a family that asks for care for an
elderly person, and follow the outcome.

**Controller.** None: the site is a demo with invented people and says so (decided on 2026-12-23).
The project is an internship work and has no organisation that decides on real data. Real use
needs one first. **[legal check]** controller, processors, DPO.

| Data subject | Data | Where |
|---|---|---|
| Family member who asks | Name, email, phone, relationship | `requesters` |
| Who asks to be called back | First name and phone, nothing about the care needed. Deleted after the call, or after 30 days. **[legal check]** legal basis | `callback_requests` |
| Who answers the voice assistant | Name, phone and, after a spoken yes, the needs of the person cared for. The audio is heard and spoken by programs on our server (faster-whisper, Piper), never saved. Deleted when an operator completes or discards it, or after 30 days. **[legal check]** spoken consent | `phone_drafts` |
| Elderly person | First name, birth year, municipality, optional full address and coordinates, care needs, languages, diet, cooking habits, religious practices to respect, pets, smoking | `care_recipients` |
| The request | Hours, period, gender preference for intimate care, free text, needs extracted by the LLM, consent dates | `care_requests` |
| Caregiver | Name, email, phone, birth date, gender, municipality, optional full address and coordinates, languages, skills, qualifications, availability, habits, presentation, date the privacy notice was accepted | `caregivers` and related tables |
| Staff | Name, email, role, password hash, encrypted 2FA secret | `users` |
| Everyone who acts | Action, time, IP address, ids | `audit_logs` |

Care needs, diet and religious practices can reveal health or belief: they are treated as special
categories (art. 9). The system asks for needs, not diagnoses, but a family can still write one in
the free text. Nationality, religion and ethnicity are not fields, filters or criteria.

**Flow.** The family fills in the form and declares consent → an operator calls and confirms it →
code applies the hard filters → the LLM scores each remaining caregiver on a fixed rubric → code
computes percentage and top 3 → the LLM explains strengths and weaknesses → an operator chooses,
asks the caregiver if she is available, and only after her yes contacts the family.

**Recipients.**

| Who | Receives |
|---|---|
| Operators and admins | Requests, caregiver profiles, matches |
| The chosen caregiver | From a link in an email (3 days, one answer): type of care, days, hours, period, town, distance and the skills needed, never who the family is |
| The family | By email, and on its page after a one-time code: first name and availability of the proposed caregiver, and the operator's note |
| OpenRouter and the model provider (Muse Ember 1.1) | Section 3, only with `LLM_MODE=live` |
| The email provider | Address, first name and text of each email. Notices about work (#100) say that something happened and link to the page: fixed texts, never needs, names or notes |

Before sending, the family can choose to keep its unfinished answers in its own browser for 7 days
after the last change. They never reach the server, and they are not encrypted: whoever uses the
same browser can read them. The form says so before saving (ADR 0008).

The map server that searches streets is our own; no public geocoder is used (ADR 0007).

## 3. What the LLM receives

Never: names, emails, phones, addresses, ids, birth dates, and the caregiver's age and gender.

It does receive the elderly person's age, needs, languages, diet, habits, religious practices to
respect, hours and period; the caregiver's skills, experience, qualifications, languages and
habits, and the distance; the free texts of both, after known names, streets, emails and phone
numbers are removed.

This is pseudonymised data, **not anonymous data**: free text can still identify someone, for
example through a relative's or a doctor's name that the system does not know.

Today there is no data processing agreement with a provider and no guarantee on where the data is
processed. That is why ADR 0006 allows synthetic data only.

## 4. Necessity and proportionality

- **Legal basis.** Families: explicit consent for health-related data, art. 9(2)(a), declared in
  the form and confirmed by an operator before the search. **[legal check]** whether the family
  member can give it for the elderly person, and in which cases a legal representative must.
  Caregivers: they accept a privacy notice when they apply. **[legal check]** the legal basis
  (steps before a contract is a candidate) and the text of the notice.
- **Minimisation.** One question per need; the municipality is enough, the address is optional;
  free text is optional. The LLM gets no identifiers.
- **Withdrawal.** The family can cancel, or withdraw the consent, from its personal link until
  the search starts; afterwards an operator closes the request. It stops the processing at once;
  the data is deleted when the retention period ends.
- **Retention.** Every night the worker erases requests closed or cancelled 12 months before and
  applications rejected 6 months before (`app/retention.py`). Of a request, the year, the kind of
  care, the scores and how it went stay, with no id, place or text (`past_outcomes`); so few
  people may share a combination that **[legal check]** is needed before calling it anonymous.
  Audit rows stay without details. Backups keep erased data until they expire (14 days).
  No limit yet for requests never closed, candidates never reviewed, audit logs, LLM call logs
  and emails.
- **Access, rectification, erasure, portability.** An admin prepares a copy (JSON and plain
  text) and erases the data, from the page of the request or of the caregiver; both are audited.
  The copy leaves out other people and lists the free texts to read first, since they can name
  someone. Erased data comes back with a restored backup: the erasures made after it have to be
  repeated. Emails already sent are not in the copy. How to check who is asking is not defined
  **[legal check]**. Caregivers correct
  their own profile, except name and birth date. An operator can correct their contacts, the hours,
  the period and a few other terms of a request.
- **Information.** Both forms say in plain Italian that an AI service is used and that a person
  decides. A complete notice (arts. 13-14), with controller and rights, is missing.

## 5. Risks and measures

Likelihood and severity are the team's estimate for a real service, with today's measures.

| Risk | Measures in place | Still missing | Risk today |
|---|---|---|---|
| **Unauthorised access to health data or home addresses** | argon2 passwords, mandatory 2FA for staff, roles checked by the API, signed links and cookies that expire, one family session per request (7 days), a browser remembered for 30 days skips the 2FA code but not the password and can be revoked, audit of staff access to requests, caregiver profiles and matches, with a page for the admin | Encryption at rest | High |
| **Data sent to the LLM is reused or leaked** | No identifiers, free text cleaned, prompts and answers not stored in the call log, demo mode by default (nothing is sent) | Agreement with an EU provider or a self-hosted model | High |
| **Discrimination in the choice of caregivers** (art. 10 D.Lgs. 276/2003) | No protected characteristics (a test enforces it), age and gender hidden from the LLM, fixed rubric, weights visible and versioned, gender only as a preference for intimate care, a test that another gender or age gives the same score, [selection rates by gender and age](fairness.md) | An acceptable threshold and a check on enough cases, evaluation on the real model (#93) | Medium |
| **Decisions left to the machine** (art. 22) | Code computes the ranking, the operator chooses and sends, strengths and weaknesses shown with reasons, a notice reminds to check | Caregivers excluded by the filters or ranked fourth are not told why, and have no way to contest (#110 helps the operator only) | Medium |
| **Wrong or invented explanations** | Schema validation, reasons shown for each score, operator check | Faithfulness never measured on the real model (#93) | Medium |
| **Manipulation through free text** (prompt injection) | Text passed as delimited data, output validated, percentage computed by code, dedicated eval case | Live evaluation (#93) | Low |
| **Data kept too long** | Nightly erasure after 12 and 6 months | Limits for requests never closed, candidates never reviewed and logs | Medium |
| **Loss of data** | Database volume kept across restarts, daily encrypted copies kept 14 days (the server has only the public key), restore tested in CI | Copies outside the server: ready, to be configured | Medium |
| **Unsuitable caregiver near a vulnerable person** | Identity and qualification checked in person by an operator, main qualification required and not expired, operators see the ones about to expire | - | Medium |

## 6. Before any real data

1. Name the controller and sign the agreements with every processor **[legal check]**.
2. Replace the LLM endpoint: EU provider with a GDPR agreement, or self-hosted model.
3. Complete privacy notices **[legal check]**.
4. The production setup of `infra/` on a real server, with backups copied elsewhere and a restore
   tried by whoever will have to do it.
5. A retention period for logs, requests never closed and candidates never reviewed.
6. Live evaluation (#93) and fairness check (`docs/fairness.md`) on enough cases, with acceptable
   thresholds decided first.
7. Clarify whether the service is job placement (*intermediazione*), which needs an authorisation
   and registration under D.Lgs. 276/2003 **[legal check]**.
8. Ask the view of families and caregivers (art. 35(9)), or record why it was not done.
9. If a high risk remains after these measures, consult the Garante before starting (art. 36).

## 7. AI Act

A system that ranks candidates for a job is probably high-risk (Annex III, employment)
**[legal check]**. After Regulation (EU) 2026/1744, those obligations apply from 2 December 2027.
Already useful for them: human oversight, model, prompt and weights versions on every match,
technical documentation in `docs/`. Missing: risk management process, accuracy figures, bias
figures on enough cases, instructions for the operators.

## 8. Residual risk and sign-off

With today's measures the residual risk is **high** for real data and **negligible** for the
synthetic data in use. To be assessed again when section 6 is done, and whenever the data, the
model or the purpose changes.

| Role | Name | Date | Opinion |
|---|---|---|---|
| Controller | not defined | - | - |
| DPO, if appointed | not defined | - | - |

Sources: [AI Omnibus, dates](https://www.whitecase.com/insight-alert/eu-ai-omnibus-enters-force-amending-ai-act) ·
[D.Lgs. 276/2003](https://www.bosettiegatti.eu/INFO/norme/statali/2003_0276.htm)

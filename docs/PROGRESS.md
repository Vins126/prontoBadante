# Progress log

Newest first. One entry per merged PR: date, PR, what changed, what was not verified.

## 2026-12-24: the demo matches any request without a key (#168)
- `LLM_MODE=demo`, now the default of `.env.example`: a request with recorded answers uses them, any other
  is judged by fixed rules on the same rubric (`api/app/matching/simulated.py`) and its page says that no
  AI judged it. Tests, evals and CI stay on `replay`, where a missing recording is an error.
- Those answers teach nothing to the learned ranking, also after an erasure.
- Demo requests and applications arrive over the last weeks, no longer all in the same minute.
- The summary of a request also shows cooking habits and religious practices to respect.
- Dependabot no longer proposes a Python newer than 3.12 for the image.
- New README screenshots: the texts no longer carry English codes.
- Checked: all 30 requests by rules, and an edited request from form to proposals in Chromium.
- **Not verified:** how close the rules come to the model. They are a stand-in, not measured.

## 2026-12-24: first live evaluation of the matching (#93)
- Nine runs of the 17 cases on Muse Ember 1.1, three for each version of #72, 1.65 USD: table, failures and
  limits in [eval/README.md](../eval/README.md#latest-results).
- `eval/run_eval.py --max-cost` stops before the next case once the budget is spent, and lists the cases
  not scored. Each run records its commit.
- Manual workflow `eval.yml`, at most 2 USD a run. It needs the `LLM_API_KEY` repository secret.
- **Not verified:** the workflow on GitHub, because the secret is not there; faithfulness with a judge
  other than the model under test.

## 2026-12-24: explanations in plain Italian, order no longer by chance (#72)
- The model reads the wording of the web forms, and judgements in words, instead of codes and numbers. No
  code, field name or score is left in the 242 new recorded answers: a test reads them all.
- Three evals before and three after showed a worse first choice with the new prompts (30 of 48, it was
  41). Two causes, both chance, fixed in code: what the family did not ask about now scores 3 for
  everybody, and ties go by relevant experience instead of by identifier (migration 0019, ADR 0003).
  Then 46 of 48.
- The reason of the qualifications names them: it said "verified and not expired" about everyone.
- Every active or busy demo caregiver has a verified main qualification; none had.
- `app.matching.record` resumes without paying twice, and starts from the default weights.
- Fairness check repeated on the new answers.
- **Not verified:** real requests. The 17 cases are invented, and the fixes came from looking at them.

## 2026-12-23: phone line, more calls finished and no false yes (#166)
- The 20 invented calls that reach the end are 19, they were 9; with a second, poorer voice 16, they were
  1. No wrong answer accepted. Table and limits in ADR 0011.
- A yes counts only when the sound agrees with the words. Before, a short "no" could be taken for "sì".
- An answer not understood twice is left to the operator and the call goes on. The number and the consent
  are never left out; two questions left out in a row still reach a person.
- Names are asked with a whole sentence: "mi chiamo Anna".
- **Not verified:** a real voice, Safari, arm64. With a television near and the second voice only 1 call
  of 4 reaches the end.

## 2026-12-23: K27 phone line, part 2: it listens and talks (#112)
- `api/app/phone/line.py` answers the calls that a test Asterisk passes on: keys at any moment, a person
  on request, the confirmed answers kept also when the line drops. faster-whisper listens and Piper
  talks, both on our server; no sound is written or sent anywhere.
- `/telefonata`: a simulated call in the browser, linked from the home page when `PHONE_DEMO_URL` is
  set. Asked by Vins: there is no real number.
- `docker compose --profile phone` starts it, `--profile switchboard` adds Asterisk and two softphones.
- `eval/phone_calls.py`: 20 invented calls with noise. No wrong answer accepted, 18% repeated, but only
  9 calls finished without a person. Numbers and limits in ADR 0011.
- A whole call in Chromium, spoken by a synthetic voice: 22 answers understood out of 22, the draft
  complete, the reply 1.4 seconds after the last word. Calls also with real SIP phones and the images.
- **Not verified:** a real voice, Safari, arm64 (Mac and server), a real phone line. Port 8090 is for
  one's own computer: nothing limits who calls. The images take about 4 GB.

## 2026-12-23: K27 phone line, part 1: questions and drafts (#112)
- ADR 0011, accepted by Vins: a guided questionnaire by voice, open-source parts on our server.
- `api/app/phone/`: the whole conversation as code, tried on text. Consent before any question on health,
  every answer repeated and confirmed, a person at any moment and after two answers not understood.
- What it leaves is a draft (`phone_drafts`, migration 0018, 30 days). The operator calls back, goes
  through the family form already filled in, asks for the consent again and only then it is a request.
- Without consent, or when a person is asked for out of hours, only name and phone, as for a call back.
- **Not verified:** no audio yet, and nobody real has answered these questions. A request needs an email
  address: with a caller who has none, the operator asks for the one of a relative.

## 2026-12-23: K26 documents of the qualifications (#111)
- On her own page a caregiver adds a photo or PDF (10 MB) to a qualification not verified yet. The
  operator opens it next to the qualification: each opening is in the audit log.
- The type comes from the bytes, never from the name. ClamAV on our own server scans every file; with no
  answer from it the file is refused. Off until `DOCUMENT_SCANNER` is set (`documents` profile).
- Encrypted (AES-GCM, key from `SECRET_KEY`) in PostgreSQL, not on disk: backups, restore and erasure
  cover it as they are. Reasons and limits in ADR 0010.
- After the verification the file cannot change. It is part of the copy of her data. Neither the matching
  nor a prompt reads it (test).
- **Not verified:** the ClamAV container with its full signatures (tried here: ClamAV 1.5.5 with one test
  signature; CI starts the container), its memory on the Oracle server, Safari.

## 2026-12-23: K28 monthly cost estimate (#113)
- The operator (request page) and the family (with the proposal, after the code) read an indicative range:
  minimum pay for CS and DS, thirteenth month, TFR and contributions; live-in, nights and by the hour.
- Official figures in `api/app/data/domestic_pay.json`, one entry per year with source and dates. After its
  last day a table is used only with a warning, after another year not at all.
- Computed by `api/app/costs.py`, which the matching may not import (test).
- Checked against published examples: live-in CS 19,785.50 euro a year, INPS for 20 and 30 hours a week.
- **To do in January 2027:** the entry for 2027, once the Ministry and INPS publish it. Until then every
  job that starts in 2027 shows the warning.
- **Not verified:** nobody who prepares payslips has checked it. No published example found for a whole
  month by the hour or by night. Fewer than six nights a week are counted in proportion.

## 2026-12-23: K21 caregiver application in five languages (#106)
- `/candidatura` in Italian, English, Romanian, Ukrainian and Spanish, errors and summary included. The
  person picks the language: it is never guessed from the browser, saved or sent. After a reload the form
  is in Italian again, with the answers kept.
- The Italian text is the key (`web/src/lib/i18n/texts.ts`): a new text without its four translations does
  not compile, and a test reads every step in Ukrainian looking for words left in Latin letters.
- Same values as before for the matching; free text in any language.
- Under a translated privacy notice the form says that the Italian text counts, and shows it.
- **Not verified:** the translations were written by an AI. They need a native speaker for each language,
  and the privacy notice also a lawyer. The caregiver's own page and the emails are still in Italian.

## 2026-12-23: K25 "why not her?" (#110)
- Under a proposal, "Perché non un'altra badante?": the operator looks for a caregiver by name and reads
  each requirement, asked and offered, passed or not. Same filters as a search, same words as the
  alternatives; busy, suspended and not yet approved are explained.
- If she passes all of them: her place among the ones judged and the percentage, or that she was beyond
  the 12 the AI reads, or that she was not there then. Also when the family refused her, or she is the one
  being replaced.
- Nothing is read until the operator asks; each answer is audited.
- **Not verified:** the requirements are the ones of today, the place is the one of the last search. For
  searches made before #109 nobody knows who was judged, and it says to search again.

## 2026-12-23: K24 try new weights before saving them (#109)
- "Prova sulle ricerche fatte" under the weights: in the last 50 searches, who would enter or leave the
  first three, with the percentages now and then. Only arithmetic on saved scores, with the same code a
  search uses: no LLM, nothing changes. Admin only, audited.
- `match_scores` (migration `0016`): from now on a search keeps the scores of everybody judged, up to
  12, not only of the first three. Numbers without reasons. They go with the search or the caregiver,
  and are in the copy of her data.
- **Not verified:** searches made before this have only the first three: there the order can change but
  nobody can enter, and the page says so. Beyond the 12 judged nobody is known.

## 2026-12-23: the privacy page says this is a demo
- `/privacy` no longer announces a notice still to come: the site is an internship demo with invented
  people, so it names no data controller. Decided by the owner; real use would need one
  (`docs/dpia.md`). `CONTACT_PHONE` stays empty until the phone line of #112 has a number.
- **Not verified:** a legal reading.

## 2026-12-23: K23 quick replacement (#108)
- "Sostituzione della badante" on a request with a placement, active or ended: a new request with the
  same needs, linked to the first (migration `0015`). The operator only gives the dates. The needs are
  copied, so editing the new request does not change the first one, which keeps its history.
- Whoever already worked for the family is neither searched nor offered as an alternative, back to the
  first request. One search at a time.
- Temporary: it has an end, and the night after the substitute's hours are free again. The first
  caregiver keeps hers. Permanent: her placement is ended by the operator, as always.
- The consent holds for 12 months from its confirmation. If it is older, or was withdrawn on any request
  of the family, the operator confirms it again before the search.
- **Not verified:** a legal check of the 12 months. The family is not told by email that a search
  started. If the first caregiver comes back later than planned, a new replacement is needed.

## 2026-12-22: K22 diary, notes and change of operator (#107)
- "Diario della richiesta" on the request page: what happened in order, from the access log rows that
  move a request on, with who did it and the caregiver concerned. Page views stay out.
- Internal notes (`request_notes`, migration `0014`): no family page, email or prompt reads them, and a
  test lists the files that may. In the copy of a family's data they are marked to be read first. They
  go with the request; those that name a caregiver go with her. Author or admin can delete one.
- "Chi segue la richiesta" gives it to any active operator or admin, audited. The queue has "Solo le mie".
- **Not verified:** nobody is told by email that a request was given to them. The diary of older
  requests shows only what the access log already had.

## 2026-12-22: K19 a learned ranking, only in the shadow (#104)
- `app/matching/learning.py`: cases from the answers of the families (seven scores, yes or no), a
  LightGBM model compared with the explicit weights on answers it has not seen. Under 200 answers, or
  40 of each kind, it refuses.
- With `SHADOW_MODEL` the worker logs the order the model would have given, after the proposals are
  saved. Off by default, never shown, not in the API image. ADR 0009 says what would justify more.
- **Not verified:** there are no real answers, so nothing is known about its quality. The invented
  ones only try the code. Two proposals of the same request can end up on both sides of a comparison.

## 2026-12-22: K17 who fits after a search without results (#102)
- "Da fare oggi" says "Rifai la ricerca per …" when the last search of a request found nobody and an
  active caregiver now passes the hard filters. One line per request, with the names.
- Computed when the page opens, from the state of the data: a caregiver just approved, new hours, a
  job that ended, a wider distance or an edited request all count. No LLM, nothing starts by itself.
- **Not verified:** it cannot be dismissed: it goes away when the search runs again or she no longer
  fits. Requests that already have a proposal are not looked at, even if all three were refused.

## 2026-12-22: K15 emails to caregivers and operators (#100)
- A caregiver hears that her application arrived, was accepted or not, and that her profile is paused
  or active again. Operators hear of a new request, of a caregiver's answer (whoever chose her, or
  everybody) and of a failed search.
- `api/app/notices.py`: saved with the action, sent by the worker. A mail server that is down is tried
  again for about a day. If the worker dies while an email is leaving, it is not sent again.
- Fixed texts: first name and link only. What is no longer true when it is time to send is dropped.
- "Avvisi per email" in "Il tuo account" turns them off (migration `0013`). On for every operator and
  admin.
- **Not verified:** a real mail server. An email accepted by the server and then lost is not noticed.
  A notice that could not be sent for a day is only in the log.

## 2026-12-22: K14 a few hours do not make a caregiver unavailable (#99)
- Accepting a proposal takes only the hours of that request. A search, a choice, a sending or an
  acceptance that meets them is refused, on the real dates: nights across midnight, periods that end,
  placements still to start. Between two jobs there are always 30 minutes.
- `busy` stays for who lives with a family, or has no free hour left in her week. New hours in her
  profile, or the end of a job, make her `active` again.
- No new table: a commitment is a `placed` request with its accepted match (`matching/commitments.py`).
- "Impegni in corso" on the operator's page and "I tuoi impegni" on her own: hours only, no family.
- **Not verified:** the 30 minutes are a guess, the same in town and between towns. One proposal at a
  time stays (#85), even for different hours. Caregivers placed before this change stay `busy` until
  the job ends. The family still reads her whole availability, without the hours already taken.

## 2026-12-22: remembered computers can be seen and revoked (#120)
- "Il tuo account" (the name in the header): the browsers that skip the second factor, with first and
  last use, and "Dimentica" for one or all. An admin forgets those of another account from
  `/admin/utenti`.
- New table `remembered_devices` (migration `0012`), with "Safari su Mac" and not the whole user agent.
  A new password, a new second factor or a disabled account delete the rows; so does the night job
  when they expire.
- Computers remembered before this change are asked for the code once.
- **Not verified:** Safari. Forgetting a computer does not close a session already open there: that
  takes a new password.

## 2026-12-22: pages for the accounts and the access log (#98)
- `/admin/utenti`: staff accounts, a new one, disable and enable, a new second factor after a lost
  phone. Every change asks for a confirmation; nobody can touch the own account.
- `/admin/accessi`: who did what and when, in Italian, by person, action and period. From a request
  or a caregiver, "Chi ha visto questi dati" shows only the rows about them.
- `GET /admin/audit` takes the filters and returns the name of who acted. A test fails when the API
  writes an action without an Italian label.
- **Not verified:** Safari. Caregivers' accounts can be disabled from the API only. The log says that
  a proposal was opened, but not from which request.

## 2026-12-22: forgotten passwords and disabled accounts (#97)
- "Password dimenticata?" on the login page: a link by email, valid 30 minutes and once, for staff
  and caregivers. The answer is the same for addresses without an account, and the lookup comes
  after it. The token is after `#`, so it stays out of the server logs.
- A new password ends every session and forgets the remembered browsers; the second factor stays.
- Admin API: `PUT /admin/users/{id}/active` and `POST /admin/users/{id}/totp-reset`, never on the
  own account, so an active admin always remains. Their page comes with #98.
- Login attempts failed before a reset no longer count towards the limit.
- **Not verified:** Safari, a real email server. If the only admin loses the phone, the second factor
  has to be reset in the database.

## 2026-12-22: copy and erasure of a person's data (#96)
- Admin only, on the page of a request and of a caregiver: a copy as JSON and as Italian text, and
  the erasure, typed to confirm. Contract: `GET /admin/{requests,caregivers}/{id}/personal-data`,
  `DELETE /admin/{requests,caregivers}/{id}`. Both audited.
- `personal_data/fields.py` says for each column whether it is in the copy, and why not: a test fails
  on a new table or column that nobody decided about.
- Families do not get the reasons behind the scores, because they describe the caregiver; caregivers
  get theirs, and nothing about the family.
- A caregiver leaves old searches too, with the notes that name her. Not while she is placed or in
  an open proposal; a request must be closed first.
- **Not verified:** Safari; a legal check. Nothing tells the admin how to identify who is asking.

## 2026-12-22: old data is erased (#67)
- Every night: requests closed or cancelled 12 months before, with the family, and applications
  rejected 6 months before, with the account. `python -m app.retention` only counts.
- `past_outcomes` keeps year, care type, scores and outcome, with no id. Audit rows lose details,
  LLM calls lose the link to the match. A test looks for the person in every table.
- Migration `0011`: `care_requests.closed_at`, set when the status changes. For requests already
  closed it is the last change, so they may be erased later than 12 months, never earlier.
- **Not decided:** the data controller in the privacy texts, and how long to keep requests never
  closed and candidates never reviewed. They are not touched.
- **Not verified:** a legal check. Erased data stays in the backups until they expire (14 days).

## 2026-12-22: K16 the run of every night and "Da fare oggi" (#101)
- The worker queues one `daily` job at 03:00 in Rome, on the `jobs` table. A unique index (migration
  `0010`) keeps one run however many workers there are; after days off, one run catches up.
- Today it deletes the expired callbacks (#59). #67 adds the retention of requests and caregivers.
- Operators see "Da fare oggi": the 30-day check, families silent for 3 days after the proposal or
  the last call, verified qualifications expired or within 60 days of it and not renewed. Computed
  when the page opens (`GET /todo`), audited with ids only.
- **Not verified:** Safari. Nobody gets an email: operators see the list when they open the page.

## 2026-12-22: K10 releases, deployment and alerts (#95)
- `release.yml`: release-please opens the release pull request; merging it builds the arm64 images,
  publishes them on GHCR and runs `infra/deploy.sh` over SSH. Off until `RELEASES` is `on`.
- `deploy.sh`: backup first, then the new version; if it does not answer, back to the previous one.
  The smoke test tries a version that does not start and one that does.
- Uptime Kuma in the `monitor` profile. The worker calls it every minute from its main loop
  (`WORKER_HEARTBEAT_URL`): a stopped or stuck worker goes silent.
- CI fails when the tests cover less than 85% of `app/matching` (93% now).
- **Not verified:** the workflow itself, GHCR and SSH, which need a server and the settings listed
  in `infra/README.md`. No alert was received from Uptime Kuma: only the worker's calls are tested.

## 2026-12-22: checks no longer stop when a registry refuses a download (#137)
- `infra/pull-images.sh` runs before the API, end-to-end and production-stack jobs: it tries
  `public.ecr.aws` three times, then takes the same official image from `mirror.gcr.io`.
- The API job starts PostgreSQL from `docker-compose.yml`, because GitHub downloads a service
  container before any step, with no second chance.
- **Not verified:** a refusal of both registries. `ghcr.io` and Docker Hub images are not covered.

## 2026-12-22: K9 production stack, encrypted backups, demo reset (#94)
- `infra/compose.prod.yml`: nginx with HTTPS is the only thing reachable; certbot renews; API,
  worker, web and database stay inside. Steps for a clean server in `infra/README.md`.
- Daily `pg_dump` encrypted with a public key, 14 days, optional copy elsewhere. The restore refuses
  a database with tables.
- `demo` profile: invented data, wiped every night at 02:30 UTC, emails in Mailpit, a notice on
  every page.
- `infra/smoke-test.sh` starts it all and checks HTTPS, ports, client address, logs, restore and
  reset; the new `Infra` workflow runs it on arm64. It found two mistakes: another container could
  take the address of nginx, and the access log kept the tokens of the email links.
- The web calls `/api` on its own origin in production, so the image does not know the domain.
- **Not verified:** a real server, a real certificate and its renewal, the upload to Object Storage.
  There is no command yet to create the first admin without the demo data.

## 2026-12-22: K18 fairness check on the proposals (#103)
- `python -m app.matching.fairness`: selection rate and average percentage by gender and age band,
  from the recorded answers. Results and limits in `docs/fairness.md`; a test keeps it current.
- Counterfactual tests: another gender or age gives the same prompts and percentages; a stated
  preference for intimate care moves only its own criterion.
- `execute_match` now uses `load_pool` and `judge_pool`, shared with the check. Same behaviour.
- **Not verified:** real people. Few cases for men and for the oldest band, so no conclusion there.
  Presentations that reveal gender or age are not rewritten by the test.

## 2026-12-22: K20 the family answers from its page (#105)
- The status page opens the proposal after a six-digit code sent by email: caregiver's first name,
  availability and the operator's note. Two large buttons, "Accetto" and "Vorrei un'altra
  proposta", each with a confirmation. The proposal email links to that page.
- A yes only tells the operator, who calls and confirms: the placement starts then. A no takes
  effect at once and brings the operator back to the choice.
- The queue puts these requests first, with "La famiglia ha accettato". Reading and answering write
  audit rows with the family as actor. Migration `0009`; proposals sent before it show no note.
- **Not verified:** Safari, a real phone, a screen reader, a real email server. Who has the
  family's email can answer for them: the code goes to the same address as the link.

## 2026-12-22: U7 staff pages that look alike (#89)
- One `BackLink`, one `StatusBadge` for caregivers (same colour in the list and in the profile),
  the same width and title size on every operator and admin page.
- "Approva" is the main button of the caregiver review until another decision is picked.
- The admin page says "AI", not "LLM". The name of the `LLM_MODE` setting stays as it is.
- A test reads the source of the staff pages, so a new page that breaks these rules fails.
- New README screenshots and GIF. They still show the recorded reasons with English terms: to be
  taken again after #72.
- **Not verified:** Safari, a real phone, a screen reader.

## 2026-12-22: "Chiamatemi" really asks for a call (#59)
- "Chiamatemi" sends only first name and phone (`POST /family/callbacks`, own rate limit). The
  person is done: the form can go on, but does not have to.
- Operators see "Da richiamare" above the queue, oldest first, with a link to call. "Ho chiamato"
  deletes name and phone at once. A full form from the same phone replaces the callback.
- Retention, to confirm: 30 days when nobody answers. Expired rows are deleted when the list is
  opened or a new one arrives, until the scheduler of #101 exists.
- Audit rows hold ids only. Migration `0008`.
- **Not verified:** Safari, a real phone. The notice next to the button needs a legal check. Rows
  are not assigned: two operators can call the same person.

## 2026-12-22: U5 the proposed caregivers side by side (#86)
- One table instead of three cards: a row for each criterion on which they differ, the reason one
  press away, strengths and points to check, then "Scegli". Equal scores are in one line below.
- No caregiver stands out before the operator chooses. The note and the confirmation come after.
- The page recalls what the family asked for: opening it also writes `request.viewed`.
- After each action the focus goes back to the title, next to the next step or the notice.
  Notifications moved to the top centre, away from the cards.
- On a phone each row stacks the caregivers by name.
- **Not verified:** Safari, a real phone, a real screen reader.

## 2026-12-22: U6 a home page that explains the service (#87)
- Headline, the two paths as large buttons, a link to check a request, three steps, an
  illustration drawn for the project, and a footer with privacy and staff access.
- New `/privacy` page: what is asked, who sees it, what the AI gets, what stays in the browser. It
  describes what the system does today and says that the legal notice is missing (no data
  controller yet, see `docs/dpia.md`). Page and footer say not to enter real people's data.
- A phone number shows only with `CONTACT_PHONE` in `.env`, read when the web image is built.
- **Not verified:** Safari, a real phone, a legal reading of the privacy page.

## 2026-12-22: K4 caregivers keep their profile up to date (#88)
- `/badante`: status in plain words, availability, phone, address and distance, languages, skills,
  qualifications, habits. One section at a time; what is being written survives a reload and an
  ended session. The login brings caregivers here.
- Saving reads the profile again first, so it never undoes what an operator changed meanwhile.
- New qualifications start unverified; saved ones can only be removed, and the last verified main
  one of an approved caregiver stays until its replacement is verified (`409`).
- Skills changed after the approval are flagged in the operator's list and page until an operator
  confirms them. The caregiver keeps being proposed meanwhile.
- Operators can change email (also the login), phone, address and distance.
- Every change writes an audit row with field names, never values. The operators' internal note is
  no longer in the caregiver's own profile. Migration `0007`.
- Steps 2-7 of the application form moved to `caregiver-fields.tsx`, shared by both pages.
- **Not verified:** Safari, a real phone, a screen reader. Name and birth date still cannot be
  changed by anybody, and there is no "forgotten password" for caregivers.

## 2026-12-22: K3 the caregiver says yes first (#85)
- After the choice the operator asks the caregiver, by email or on the phone. The proposal goes to
  the family only after her yes (`409` otherwise). A no brings the operator back to the choice.
- The email holds a signed link to `/proposta`: 3 days, one answer, token in the fragment so it
  reaches no server log. The page shows the work, the town and the distance, never the family.
- A caregiver chosen for a request cannot be chosen for another until that family answers or the
  request closes. The operator can change the choice before the family is contacted.
- Editing a request cancels a yes not used yet. Migration `0006`; choices already made and not
  sent need her yes.
- **Not verified:** Safari, a real phone, a real mail server.

## 2026-12-22: K31 opening a match is audited (#124)
- `GET /matches/{id}` writes `match.viewed`, with ids only, when the match has a result to show.
  The polling of a running search writes nothing.
- `GET /requests/{id}/matches` answers with id, dates, status and outcome only: scores and reasons
  need the match to be opened.
- **Not verified:** every reload of the page writes a row; nobody has judged if it is too many.

## 2026-12-22: U4 the operator queue says who and what next (#84)
- Five groups by next action, each with its count: to call, ready for the search, caregiver to
  choose, waiting for the family, closed. The page opens on who to call, oldest first.
- Each row: family name, first name of the person, type of care, municipality, start date, age of
  the request, and a button named after the next action. On a phone the rows stack.
- Search by name or municipality, in every group. The searched text is not kept in the browser.
- Contract: `GET /requests` takes `group` and `q` and returns `counts`; `CareRequestSummary` has
  the names and the start date.
- The list now names who asks for care, so every page shown writes a `request.listed` audit row
  with the ids, never the searched text.
- **Not verified:** Safari, a screen reader, thousands of requests. As in the caregiver list, the
  searched text is in the API address, so a server access log can contain it.

## 2026-12-22: K7 README and DPIA say only what exists (#92)
- README (both languages): deletion, export, backups, deployment and live evaluation are marked
  as planned, each with its issue.
- `docs/dpia.md` describes the system as it is, risk by risk, and lists what must change before
  real data. The data controller is an open point; what needs a lawyer is marked.
- Status in `AGENTS.md` and `eval/README.md` refreshed. Found on the way: opening a match writes
  no audit row (#124).
- **Not verified:** no lawyer or DPO has read the DPIA.

## 2026-12-22: K30 continue the family form later (#121)
- "Continua più tardi" on every question: it explains what saving means, and only "Salva su
  questo dispositivo" writes anything beyond the tab (ADR 0008). Later changes are saved too.
- On return the form offers to continue from the same question or to delete and start again,
  without showing whose answers they are.
- Saved answers go away after sending, on request, or 7 days after the last change. The consent
  is never saved: it is asked again.
- **Not verified:** Safari, a real phone, a screen reader.

## 2026-12-22: K6 outcome note kept, honest health check (#91)
- The note on the family's answer was validated and dropped. It is now stored (migration `0005`),
  written and shown on the match card, for staff only, and never copied to the audit row. It
  stays readable while the operator picks another caregiver, until the next answer.
- `GET /health` answers `503` when the database is down (it said `ok`).
- The card of a declined caregiver is outlined instead of faded: its text had too little contrast.
- **Not verified:** Safari, a screen reader.

## 2026-12-22: U3 a simpler caregiver form (#83)
- "Quando puoi lavorare?" needs only the type and the days: hours are suggested by type and
  chosen from a list, the start date is today, one sentence repeats the choice. End date and
  duration are folded away and open by themselves when they hold an error.
- Same compact header and fixed bottom buttons as the family form. The grid with the eight step
  names is gone: "Indietro" and the "Modifica" buttons of the summary lead back.
- No text under 16 px in the form. The data sent to the API is the same.
- Hours, their list and the sentence are shared with the family form in `components/form/`.
- New e2e test: on every step the buttons are in view at 390x844 and 1280x800, no small text,
  nothing off the side, no serious axe violation.
- **Not verified:** Safari, a real phone with its keyboard open, a screen reader.

## 2026-12-22: K5 declined caregivers and the private room (#90)
- A caregiver the family declined is left out of the next searches and alternatives for that
  request, and cannot be chosen again from an older one. The operator sees who was left out.
- Read from `audit_logs` (`match.outcome_recorded`): a match row keeps only its last answer.
- Live-in care without a private room is shown as a point to check with the caregiver. It is not
  a filter: caregivers cannot state this requirement yet (#88).
- `MatchOut` has two new fields (contract change). Prompts and recordings do not change.
- **Not verified:** Safari, a screen reader.

## 2026-12-22: U2 every family question fits one screen (#82)
- "Indietro" and "Avanti" stay at the bottom of the screen (`components/form/form-actions.tsx`)
  and the header is two short lines, with "Chiamatemi" always there.
- 15 screens instead of 18: diet, cooking and religious practices together; pets, smoking and
  driving together. Shorter words for relationships and needs, without descriptions.
- The data sent to the API is the same. Drafts saved on a question that moved open on its new
  screen.
- The questions are in `question-steps.tsx`, the tiles in `components/form/choice-tile.tsx`: the
  caregiver form (#83) can use both shared parts.
- New e2e test: on every question the title and the buttons are in view at 390x844 and
  1280x800, nothing runs off the side, no serious axe violation.
- **Not verified:** Safari, a real phone with its keyboard open, a screen reader.

## 2026-12-22: restarts and reloads keep access and data (#117)
- `docker compose up` loads the demo data only into an empty database: 2FA, requests, caregivers
  and proposals stay. Wiping is explicit (`--reset`). Mailpit keeps its emails; recording LLM
  answers uses `<database>_recording`. A stopped worker puts its job back in the queue.
- Staff: `/login` recognises an open session, a reload between password and code goes on from the
  code, a browser can be remembered for 30 days (password always asked). When the session expires
  the page stays, with what was typed. Filters, notes, messages and unsaved weights survive a
  reload in the same tab (sessionStorage, deleted at logout).
- Families: the status page stays open for 7 days, like the email link. Caregivers: the form
  survives a reload; the password is never stored.
- Sign-in also works from `127.0.0.1`.
- **Not verified:** Safari itself, a phone switching to the authenticator app.

## 2026-12-22: K2 a request can be cancelled or closed (#81)
- The family cancels from its status page while the request is `submitted` or `in_review`, with
  a confirmation step. Withdrawing the health-data consent is one of the reasons.
- The operator cancels (`submitted`, `in_review`) or closes (`proposed`, `outcome_sent`) with a
  reason from a closed list. A running search or a placement answers `409`.
- New endpoints: `POST /requests/{id}/close`, `POST /family/request/cancel`. No migration: the
  reason is an enum value in the audit row, no free text.
- After the search has started the family cannot cancel alone: the operator closes for them.
- **Not verified:** Safari, a screen reader.

## 2026-12-22: street addresses on our own map server (ADR 0007)
- Families and caregivers type street, number and town, or share their position, and pick the
  address from a list. Who does not find the street picks only the municipality, as before.
- Photon (`--profile maps`, OpenStreetMap data for Italy) runs on our server and only the API
  calls it. Addresses are never in API URLs, logs or prompts, and are removed from free text.
- The full address is stored and staff see it. Distances run from it, otherwise from the
  municipality centre, also for the closest caregivers of an empty search. Migration 0004; the
  LLM recordings stay valid.
- Checked: API and web suites; the end-to-end flows in Chromium without the map server; search
  and position with the real map of Italy (98% of a sample of 89,000 streets has a known
  municipality).
- **Not verified:** the `photon` image (no Docker where this was written; its script ran on a
  small map), the import on arm64, Safari. #67 must also delete the new columns.

## 2026-12-22: K1 only certified caregivers can become active (#79)
- Approving or reactivating a caregiver needs a main qualification (regional family-assistant
  certificate, OSS or UNI 11766) verified by an operator and not expired today in Italy.
  Otherwise `409`. The operator page says what is missing and unlocks after the verification.
- `QualificationOut.allows_activation` (contract change) carries the rule to the web, so it is
  written once, on the constant the matching score already uses.
- Caregivers already active are not touched. None of the 149 active caregivers of the demo
  data has a verified title: fixing the generator changes the prompts, so it goes with the new
  LLM recordings of #72.
- Checked: API, eval and web suites, and the application-to-approval flow in Chromium.
- **Not verified:** Safari, a screen reader, the other end-to-end flows before CI.

## 2026-12-22: U1 UI defects found in the review (#80)
- Text typed in form fields is as large as on phones on every screen (it shrank on computers).
- Family needs tiles and the operator's consent button no longer run off a phone screen; the
  tile icons show only from 640 px up, to leave room for the words.
- Font: Atkinson Hyperlegible Next (variable), so medium and semibold text has its real weight.
- New e2e test: typed text size and no overflow on the family form at 390 px.
- **Not verified:** Safari, a real phone.

## 2026-12-22: J1 a search with no result is no longer a dead end (#76)
- When nobody passes the hard filters, the operator sees up to three closest caregivers with
  every requirement they do not meet (asked / offered). Computed by code, no LLM, no percentage.
- From the same page: email the family (editable draft, no health data) or record a phone call,
  then edit the request and search again. The hard filters stay hard.
- New endpoints: `GET /requests/{id}/alternatives`, `POST /requests/{id}/family-contact`,
  `PUT /requests/{id}/terms`. No migration: the last contact is read from `audit_logs`.
- An empty search returns the request to `in_review`: the family no longer reads
  "Proposta pronta" when there is no proposal.
- **Not verified:** a new search with a live model after an edit (replay has no recording for
  edited requests), a real mail provider, Safari, a screen reader.

## 2026-12-22: easier hours in the family form
- Hours are lists with a suggestion already chosen for the care type (day 08:00-14:00, night
  22:00-06:00, by the hour 09:00-12:00) and a plain summary of the duration. The start date is
  already today. Safari shows a grey hour and date in empty fields, so they looked filled in.
- Day and hourly care must end after it starts; night care can end the next morning.
- A valid email link whose cookie the browser refuses says so, instead of asking for a new link.
- **Not verified** in Safari itself. The caregiver form still uses the browser's time fields.

## 2026-12-22: sign-in from Safari in local development
- Session cookies are `Secure` everywhere except plain-HTTP `localhost`: Safari drops `Secure`
  cookies there, so staff never saw the 2FA QR code and family links could not open a session.
- When the QR code cannot be shown, the login page says why instead of "invalid code".
- Checked with an HTTP client that drops `Secure` cookies on HTTP, as Safari does, and with the
  end-to-end flows in Chromium. **Not verified** in Safari itself.

## 2026-12-22: fixes from the 18 December check
- Web port: `WEB_PORT` in `.env` moves the web app, the links in emails and the CORS origin
  together. In development CORS accepts both `localhost` and `127.0.0.1`.
- The API reads the `.env` in the repository root from any working directory; `api/.env` wins.
- All 7,894 Italian municipalities instead of 40 (`app/data/README.md` has source and licence).
  The search ignores accents and punctuation, matches any word of the name and every postal
  code. The demo towns keep their coordinates, so the LLM recordings stay valid.
- Email: SMTP login, STARTTLS or TLS with certificate checks, `MAIL_REPLY_TO`. Without it the
  proposal email no longer asks the family to reply.
- Replay mode on a request without recordings fails at the first attempt and the operator reads
  why, instead of three retries behind a progress bar.
- Tests run on `<database>_test` and ignore `.env`: they no longer wipe the development data.
  The seed restores the default weights when none is active.
- Checked: API, eval and web suites; the four end-to-end flows and the replay message in
  Chromium with the web on port 3100, the API started from `api/` and a fake mail server.
- **Not verified:** a real mail provider, `docker compose` with another `WEB_PORT` (only its
  resolved configuration), Safari (session cookies are `Secure`), a live model. Staff and family
  sessions still need `localhost`: from `127.0.0.1` the browser does not send the cookie.

## 2026-12-17: I1 MVP integration, end-to-end tests and real model recordings (#18, #32)
- Playwright runs the four MVP flows against `docker compose` on every PR (family form and
  status page with axe, caregiver application and approval, operator match and proposal
  email, admin weights used by the next match). Mailpit catches the emails.
- Replay recordings for the 30 seed-42 requests, plus the E2E weights variant, now come
  from Muse Ember 1.1 (242 answers, 41 minutes, USD 0.38). Ids are uuid5 and
  `MATCHING_TODAY` pins the date in replay and record mode only, so prompts are stable.
- ADR 0006: the paid Ember endpoint stays the model; GLM 5.3 free refused about 5 calls in 6.
- The API trusts `X-Forwarded-For` only from `FORWARDED_ALLOW_IPS` (#32): checked that a
  header from 127.0.0.1 lands in `audit_logs.ip` and one from another address is ignored.
- Images come from public ECR and GHCR mirrors (Docker Hub rate limits); README screenshots.
- **Not verified:** the stack behind the production nginx, a live model in the browser,
  a screen reader. Explanations mix Italian and internal codes (#72). Data deletion after
  the retention period (#67) is needed before any real data.

## 2026-12-16: R9 caregiver municipality names (#69)
- Caregiver summaries and profiles include the municipality name. The operator list and
  profile display it, with “Non disponibile” for blank or missing names. Each nonempty
  list page uses two queries for the count and rows.
- Verified all 200 seeded list entries against profile responses in Chromium, plus
  blank and 120-character names at 375px. API, offline eval and web checks passed.
- **Not verified** behind the production proxy or with a screen reader. Uvicorn access
  logs include request paths and search strings.

## 2026-12-16: R6 client IP in every audit row (#47)
- Login (success, failure, rate limited), TOTP attempts, logout and caregiver application
  rows now store the client IP in `audit_logs.ip`, like the family and admin rows. Never in
  `details`. `app.audit.ip_or_none()` and `request_ip()` are the shared helpers.
- **Not verified:** real client IPs behind nginx (#32): until then the API sees the proxy.

## 2026-12-16: R7 operator queue municipality names and phone preference (#57)
- The queue shows municipality names and a “Chiamare” badge when the requester prefers
  a call. The detail page and “Punti salienti” also show the name. Blank names display
  “Non disponibile”.
- The API reads each nonempty queue page in two queries (count and summary fields).
  Consent returns the same summary. Family form inputs are unchanged.
- Verified with PostgreSQL 16, the API, eval and web suites, a production build and a
  live browser session comparing all 30 seeded requests with their details.
- **Not verified** with a screen reader or behind the production proxy. Uvicorn access
  logs include request paths and query strings.

## 2026-12-16: E4 admin dashboard, weights and LLM costs (issue #17)
- Added status counts, 30-day match volume and LLM spend, acceptance among explicit
  replies and average duration of completed matches. The Italian admin page includes
  a paginated call log and eight scoring sliders with a live total and validation.
- Weight changes serialize in PostgreSQL. Each save records the admin in the audit
  log and activates a new version while existing matches retain their original weights.
  History uses publication events because the API only returns the active weights.
- Checked seed 42, cost precision, concurrent saves, invalid inputs and role restrictions.
  Exercised the editor and pagination in Chromium against Next.js, Uvicorn and PostgreSQL 16.
- **Not verified** with a live LLM, production proxy or screen reader. After first-time
  TOTP verification I opened `/admin` directly because the login page remained visible.

## 2026-12-16: C3 guided family form and status page (#6)
- `/richiesta`: one question per screen (18, or 19 for live-in care), editable summary, answers kept
  in `sessionStorage` and cleared after sending. `/richiesta/stato`: opens the session from the
  emailed link, removes the token from the address, shows the status, sends a new link.
- "Preferisco essere chiamato" saves name, phone and `prefers_phone_call`, and says that nothing
  was sent yet: the API has no callback endpoint (#59).
- The consent text says that an AI service compares the needs without names, emails or phones.
- axe-core (new dev dependency) runs on every step in the tests; in a real browser it found no
  violation, contrast included. Full flow tried against the real API with a local mail server.
- **Not verified:** a real screen reader, a real phone, tests with elderly users, a legal check of the
  consent text. The 12-month erasure it promises has no job yet. The status page does not use the OTP:
  the API has nothing to show behind it.

## 2026-12-16: E3 match card (#16)
- `POST /matches/{id}/decision`, `/send`, `/outcome` and `/follow-up` move a completed match
  through choose, notify the family (email or phone), record the answer and the one-month check.
  Locks follow CareRequest, Match, Caregiver; out-of-order steps return 409, a mail failure 503
  with nothing changed. After `declined` the operator picks another candidate; after
  `no_answer` the answer can still be recorded. Every step writes an audit row without the note.
- The email to the family carries only the chosen caregiver's first name, availability and the
  operator note. A caregiver who is no longer active cannot be chosen, sent or accepted.
- `/operatore/richieste/[id]/match/[matchId]` shows the three candidates (stacked on mobile)
  with percent, distance, 1-5 bars per criterion whose reason opens from the keyboard,
  strengths and weaknesses, and the AI notice. It polls every 2 s while the run is going and
  shows the job progress when opened from "Trova badanti" (`?job=`). On 409 it reloads and
  says the match changed.
- `load_all` clears `matches.selected_candidate_id` before wiping, so reseeding works once a
  candidate has been chosen.
- Verified with PostgreSQL (13 new API tests), 7 Vitest tests, `next build`, and a Playwright
  run on Uvicorn + Next.js with a local SMTP sink: choice, a concurrent decision (409),
  email sent, no answer, accepted, follow-up, desktop and mobile layout.
- **Not verified:** a real LLM run (replay has no recordings yet; the browser check used the
  fake LLM of the tests), a real mail server, a link to the caregiver profile (no operator
  caregiver page yet).
- After review: a follow-up of "going_well" or "issues" is no longer final, so "ended" can still
  be recorded and the caregiver goes back to `active`. The request page links to the saved
  proposal on every visit, not only right after starting the search.

## 2026-12-16: B3 caregiver application web form (issue #4)
- Implemented the 8-step Italian caregiver application wizard at `/candidatura`
  (`web/src/app/(badante)/candidatura/page.tsx` and `web/src/components/caregiver/`),
  typed strictly against `components["schemas"]["CaregiverApplicationIn"]` from
  `@/lib/api/schema` with no nationality, religion or ethnicity fields.
- Built client-side step validation mirroring B1 schema/service rules (including Europe/Rome
  18+ age check, NUL rejection, length/range bounds, overnight shifts, live-in schedule rules,
  and expiry >= issue date), debounced/abortable keyboard-accessible municipality combobox
  (`GET /reference/municipalities`), dynamic skills selection (`GET /reference/skills`),
  revisable summary, synchronous double-submit guard, server 409/422 field-level Italian
  error mapping, and interview confirmation ("Ti contatteremo per un colloquio").
- Added 10 Vitest unit/component tests (56 total passing), including validation of the built
  payload against `api/openapi.json` and automated `axe-core` checks (`axe-core` added as a
  web devDependency). Verified `format:check`, `lint`, `typecheck`, `test`, `build`, plus a
  live Next.js + Uvicorn + PostgreSQL 16 run confirming candidate creation in the DB, 409
  duplicate handling, concurrent identical POSTs, 422 adversarial inputs, and no PII in logs.
- **Not verified:** interactive visual/mobile walkthrough and screen-reader testing in a real
  browser (jsdom does not compute CSS `color-contrast`), and production HTTPS/nginx deployment.
- After review: step 7 now shows the privacy notice the caregiver accepts (purpose, who sees the
  data, AI service without identifiers, 6-month erasure). The text needs a legal check, the name of
  the data controller and the retention job. The confirmation no longer points to the staff login.

## 2026-12-16: R8 operator caregiver review (issue #65)
- Added the Italian caregiver list and full profile under `/operatore/badanti`. Returning
  from a profile restores the name search, status and page in memory. Search rejects
  email addresses and phone numbers before sending the B2 query.
- Staff can verify qualifications, approve or reject candidates, suspend and reactivate
  caregivers, and add notes. Activation requires a CCNL level. A conflict reloads the profile.
- Verified with 16 new component tests, the web checks, B2 PostgreSQL tests and a live
  seed-42 Chromium run at 390 px and desktop width, including a two-tab review conflict.
- **Not verified:** screen readers, production proxy logs or other browsers. Opening a
  protected link while signed out returned to login once after successful first-time
  2FA in development. Reopening the link worked. The shared login and staff shell are unchanged.

## 2026-12-16: R3 login lockout (#33)
- Five password failures in 15 minutes now block only the same email and client IP.
  After 20 failures across IPs, other clients wait one second and can still sign in.
  The API releases the database connection during the delay and checks the pair again.
- An IPv6 client counts as its /64 prefix, so rotating addresses does not reset the count.
- Failed and rate-limited `auth.login` events identify the pair with a keyed digest.
  Earlier failures without a pair key count only toward the email-wide delay.
- Verified with PostgreSQL and live IPv4 and IPv6 Uvicorn requests, including concurrent
  attempts, a successful staff challenge from a second IP and the one-second delay.
- **Not verified:** client IP forwarding behind production nginx (#32), the browser flow
  and the E4 dashboard. Uvicorn's default access log still includes the peer IP.

## 2026-12-16: E2 operator request queue (issue #15)
- Implemented `GET /requests` (filtered by status, paginated, oldest `submitted` first, overflow-safe),
  `GET /requests/{id}` (full request detail + `request.viewed` audit row with no PII/health data in
  `details`), and `POST /requests/{id}/consent-confirmation` (row-locked `submitted` → `in_review`
  transition setting `consent_confirmed_at/by` and `assigned_operator_id`, `request.consent_confirmed`
  audit row, 409 on all other states). Validation errors drop submitted inputs and unexpected bodies
  return 413.
- Built `/operatore` (`RequestQueue`: status filter buttons, accessible table with `requestStatusLabel`
  badges, care type, ISTAT code, Italian request age, assignment status, pagination) and
  `/operatore/richieste/[id]` (`RequestDetail`: plain-Italian "Punti salienti", schedule/period,
  requester/recipient details, "Chiamare" badge when `prefers_phone_call`, quoted free-text box,
  consent confirmation button, and D3 "Trova badanti" button disabled until `in_review`).
- Verified with PostgreSQL 16 (18 new API tests including concurrent consent confirmation, full API
  suite), 8 new Vitest UI tests (46 total), `next build`, and a live Uvicorn + Next.js run over the
  30 seeded synthetic requests.
- Review: after a 409 (a colleague acted first) the detail page reloads the request instead of keeping
  a button that can only fail. Queue, detail, consent and match start checked in a real browser.
- **Not verified:** screen-reader walkthrough of the operator UI; the "Chiamare" badge
  in the `/operatore` table (frozen `CareRequestSummary` in OpenAPI does not yet expose
  `prefers_phone_call`, so the badge renders in the detail view and is wired to display in the queue
  if a future contract issue adds the field); navigating to the E3 match page after clicking "Trova
  badanti" (E3 route not implemented yet).

## 2026-12-16: R4 LLM call log in eval runs (#38)
- `DbCallLogger(engine)` writes to the given database; `run_match()` without a client logs
  where its session lives. The eval runner logs pipeline and judge calls in the scratch
  schema: no `ForeignKeyViolation`, nothing in the application's `llm_calls`, and the run
  reports pipeline and judge cost.
- CI runs the PostgreSQL eval tests (`EVAL_TEST_DATABASE_URL`).
- **Not verified:** a live eval with the real model (no API key here).

## 2026-12-16: R5 validation errors without submitted values (#46)
- The API now omits `input` from every request validation error, including missing-field
  errors that could return the entire form. Field paths and constraints remain available.
  Rejected keys and text quoted by email and UUID validators are redacted.
- Checked login, admin user creation, caregiver applications and family requests against
  Uvicorn and PostgreSQL, including concurrent submissions and server logs. OpenAPI is unchanged.
- **Not verified:** browser error display, production HTTPS and proxy logging.

## 2026-12-16: limit on two-factor guesses
- Wrong TOTP codes were limited to 5 per challenge, but each login opens a new challenge: who
  knew the password could keep guessing. Now 10 wrong codes in 15 minutes block the user's
  second factor (429) until the window slides.

## 2026-12-16: B2 caregiver review API (issue #3)
- Operators and admins can list caregivers by status and name search with pagination,
  view a full profile with a `caregiver.viewed` audit row, apply the B2 status
  transitions with `caregiver.reviewed` audit, and verify qualifications idempotently
  with `qualification.verified` audit.
- Approving to `active` requires a CCNL level in the request. Review and verification
  lock the target row, so concurrent operators cannot apply the same change twice.
  Validation errors on these endpoints do not echo submitted values.
- Verified against PostgreSQL with the B2 test suite, including concurrent review and
  verification requests.
- **Not verified:** the operator web UI for these endpoints (separate E-lane work),
  Italian web mappings for the new B2 error details (the generic status message is shown
  until then), and production access-log handling for search terms and caregiver IDs in
  request URLs.

## 2026-12-16: C2 family session, OTP and status (issue #13)
- The magic-link token (reusable until expiry) now exchanges for a signed
  `pb_family` cookie (HttpOnly, Secure, SameSite=Lax, 2 h) bound to exactly
  one care request; `GET /family/request` returns only the status and its
  Italian label, the same strings as `web/src/lib/labels.ts`.
- OTP: 6 digits, 10 minutes, 5 attempts, stored only as an HMAC hash in
  `audit_logs` (no OTP table in the contract), bound to the session that
  asked for it and verified under the care-request row lock, so concurrent
  attempts stop at five and a code verifies exactly once. At most 10 codes
  per request per hour. Delivery goes through an `OtpSender` protocol; the
  MVP sender simulates the SMS with an Italian email (Mailpit in
  development) and logs neither the code nor the recipient. A verified OTP
  sets the flag on the re-issued cookie without extending the session; data
  beyond the status is not exposed yet.
- Validation errors on the family endpoints no longer echo the token, the
  OTP code or the email.
- Verified with PostgreSQL (36 new tests, full API suite, eval suite) and a
  live Uvicorn flow against a local SMTP sink: submit, magic link, session,
  status, OTP email, wrong then correct code, reuse refused.
- **Not verified:** a real SMS provider (only the protocol and the simulated
  sender exist), external email delivery, the browser status page (C3), and
  production HTTPS cookie behaviour.

## 2026-12-16: R1 public form validation (#39)
- Published qualification, cooking style and password limits in OpenAPI. Rejected blank names,
  repeated weekdays, expiry before issue and care starting before today in Europe/Rome.
- Removed submitted values from validation errors for sign-up, login and family requests.
  Error messages and details stay in English (the web maps them, #34); `ctx` keeps only
  numeric limits.
- Verified with PostgreSQL, live Uvicorn requests and a local SMTP sink.
- **Not verified:** browser form flows, external email delivery or accounts with pre-existing
  passwords over 128 characters.

## 2026-12-16: A2 staff two-factor authentication (issue #11)
- Operators and admins now receive a five-minute TOTP challenge. First-time staff can
  set up an authenticator and verify a code before gaining access to staff routes.
- Setup encrypts the secret with Fernet. Verification locks the user row and records
  attempts and accepted time steps in the audit log to prevent reuse across workers.
  Five failed codes invalidate the challenge.
- Verified both roles against Uvicorn and PostgreSQL, including logout and replay rejection.
- API error details stay in English (the web maps them, #34). The login page shows the QR
  code right after the password for staff who have not set up 2FA yet.
- **Not verified:** QR scanning on a physical device, production HTTPS. A new `SECRET_KEY`
  makes the stored TOTP secrets unreadable: staff would have to enrol again.

## 2026-12-16: anonymisation and worker retries after the D3 review
- Cooking styles (free text of the public form) reached the prompts as written: now they are
  scrubbed and wrapped like the bio. Compound names are hidden also in part ("Maria" of "Maria
  Elena"); year ranges such as "2015-2020" are no longer taken for phone numbers.
- A job whose worker dies at every attempt now fails after 3 attempts and frees the request;
  before, it was claimed again forever.

## 2026-12-16: A3 roles, audit log, admin users (#12)
- `app/audit.py`: `audit(session, actor, action, entity_type, entity_id, request, **details)`
  adds a row to the caller's session (committed with the change). IP from the socket peer only.
- `GET/POST /admin/users` (staff only, emails stored lower-cased, advisory lock against
  concurrent duplicates, caregiver role refused, blank passwords refused) and `GET /admin/audit`
  (newest first).
- **Not verified:** no admin web page yet; real client IPs behind nginx (#32); FastAPI's
  default 422 body echoes the rejected input, password included, to the caller.

## 2026-12-16: no recipient in email error logs
- When the SMTP server refused a message, the log contained the family's email address. Now
  `send_email` raises `MailError` with only the kind of error.

## 2026-12-16: R2 Italian messages for API errors (#34)
- `web/src/lib/api/errors.ts` maps API errors to Italian: known English `detail` strings,
  FastAPI/Pydantic 422 items by field and type, then a fallback per HTTP status. The English
  detail stays on `ApiError` for logs only; Pydantic `input` values are never logged.
- Convention: API `detail` strings stay in English; a new user-facing error needs a mapping
  here, otherwise the UI shows the generic Italian message for its status.
- **Not verified:** pages B3, C3, E2-E4 are still placeholders.

## 2026-12-16: D3 matching pipeline (#14)
- `app/matching/service.py`: `create_match` (request must be `in_review`/`proposed`, else 409;
  match + `run_match` job; request -> `matching`) and `execute_match`: anonymised inputs ->
  extract -> hard filters (D2) -> judge (max 12 candidates, pre-ranked by code) -> `decide` ->
  explain top 3 -> save. The match row is committed before any LLM call; no LLM call inside a
  transaction; a retry deletes the match's candidates first.
- Prompts `extract@1`, `judge@1`, `explain@1` in `app/matching/prompts/`, Pydantic outputs.
- `app/matching/anonymise.py`: no names, contacts, birth dates, caregiver age or gender in
  prompts; free text scrubbed (known names, emails, phones) and wrapped with `wrap_user_text`.
- `app/worker.py`: `FOR UPDATE SKIP LOCKED`, Italian progress messages, stale-lock reclaim,
  3 attempts with backoff, then match failed and request back to `in_review`.
- Endpoints: start match, job progress, match detail, matches of a request.
- `run_match(session, request_id)` in `pipeline.py` for the eval runner;
  `python -m app.matching.record` records real answers for the 30 synthetic requests.
- **Not verified:** no call to the real model yet: tests use a deterministic fake LLM. The
  replay recordings (spec step 5) need a run with a key. The eval runner's live mode will hit
  `DbCallLogger` writing to the public schema while matches live in its scratch schema.

## 2026-12-16: web dependencies and Node 26
- Node 22 -> 26 (LTS) in `web/Dockerfile`, CI and `@types/node`; Tailwind 4.3.3 -> 4.3.5.
- TypeScript stays on 5 until `eslint-config-next` accepts 7; Python stays on 3.12 (section 3 of
  AGENTS.md). Dependabot no longer proposes those two upgrades.

## 2026-12-16: second review of wave 1, API fixes
- Public forms answer 422, not 500, to NUL characters and to texts longer than their column.
- Day, night and hourly schedules need `start_time` too, different from `end_time`: without it
  the matching read them as "any hour".
- `/family/magic-link` sends the email after the 202 (its timing revealed who has a request).
- LLM client: `Retry-After` capped at 60 s; invalid output is logged without its values.
- The API refuses to start with the public `SECRET_KEY` when `APP_ENV=production`.
- **Not verified:** real SMTP server and real OpenRouter replies.

## 2026-12-15: E1 web shell, login pages, API client (#10)
- Configured shadcn/ui (Radix + Tailwind v4) preserving `--brand` (`#0b6e4f`), 18px base typography,
  and `:focus-visible` outlines; added Button, Input, Label, Card, Table, Badge, Dialog, Sonner.
- Implemented `/login` with email/password (`POST /auth/login`), 6-digit TOTP verification
  (`POST /auth/totp/verify`), first-time TOTP QR setup (`POST /auth/totp/setup` + `qrcode`),
  keyboard-only accessibility, explicit labels, and Italian error messages.
- Implemented staff layouts (`operatore/layout.tsx`, `admin/layout.tsx`) and `StaffShell` with
  `GET /auth/me` top bar (name + role badge), role-aware nav (Richieste, Badanti, Admin for admins),
  logout (`POST /auth/logout`), and 401 redirect to `/login`.
- Added API client helpers (`web/src/lib/api/errors.ts`, `useApi`, `useApiMutation`) and 23 Vitest
  unit/component tests (mocking `fetch`).
- **Not verified:** live login/TOTP/session cookie flow against a running API (A1/A2 not yet merged);
  visual rendering and screen-reader walkthrough in a real browser.

## 2026-12-15: D1 LLM client (#7)
- `app/llm/`: `OpenRouterClient` (OpenAI-compatible, JSON output validated with Pydantic,
  up to 2 re-asks on invalid output, backoff on network errors/429/5xx honouring
  `Retry-After`), `ReplayClient` and `RecordingClient` (recordings in
  `api/tests/llm_recordings/`), `get_llm_client()` by `LLM_MODE`, `wrap_user_text()`.
- Every HTTP attempt is logged in `llm_calls` by `DbCallLogger` in its own transaction.
- `httpx` moved to runtime dependencies; default model slug `meta/muse-ember-1.1:free`.
- **Not verified:** no call to the real OpenRouter API (all tests use `httpx.MockTransport`);
  whether Muse Ember honours `response_format: json_object` and returns `usage.cost`.

## 2026-12-15: day 1, contracts and skeleton
- Monorepo skeleton: `api/` (FastAPI, SQLAlchemy, Alembic, uv), `web/` (Next.js 16,
  Tailwind 4), `eval/`, `docs/`, `infra/`, `fixtures/`.
- DB schema: 16 tables, migrations `0001` (schema) and `0002` (default weights), tested up,
  down and up again on PostgreSQL 16; `alembic check` clean.
- API contract: all MVP endpoints in `api/openapi.json`; unimplemented ones answer 501 with the
  spec to follow. Implemented: `/health`, `/reference/skills`, `/reference/municipalities`.
- Synthetic data: 200 caregivers, 30 requests (seed 42), 40 Emilia-Romagna municipalities.
- Web: home page, placeholder pages per area, typed API client generated from OpenAPI.
- CI: API (ruff, mypy, pytest with Postgres, OpenAPI drift), web (lint, prettier, tsc,
  vitest, build, generated types drift), security (gitleaks, Semgrep, Trivy). Dependabot.
- Docs: AGENTS.md, 6 diagrams, ADRs 0001-0005, 18 specs.
- **Not verified:** `docker compose up` end to end (no Docker daemon in the build
  environment; images and compose written but not run); municipality coordinates are
  approximate centroids typed by hand, to be replaced by the full ISTAT dataset.

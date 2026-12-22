# C3. Guided family form (web, accessible)

**Lane** C · **Depends on** none (C1 for the live submit) · **Wave** 1

## Context
Users are elderly people or their children, often on a phone. This is the most important
screen of the product for accessibility. Target WCAG 2.2 AA.

## Goal
`/richiesta`: **one question per screen**, large text and buttons, progress indicator,
"Chiamatemi" button always visible (sends only name + phone to `POST /family/callbacks`, #59, and
sets `prefers_phone_call=true` if the form goes on). Produces a valid `CareRequestIn` and posts to `/family/requests`.
Also `/richiesta/stato` page that reads `?token=`, calls `POST /family/session`, shows status
(needs C2 for live data; build it against the contract).

## Questions (Italian, plain language)
Per chi cerchi assistenza? → Nome e anno di nascita della persona → Dove vive? (via, o solo il comune: ADR 0007) →
Di cosa ha bisogno? (needs as big toggle cards with icons) → Che tipo di presenza?
(convivenza / di giorno / di notte / a ore) → Quali giorni e orari? → Da quando, per quanto?
→ (convivenza) C'è una stanza per la badante? → Lingue parlate → Abitudini a tavola e dieta
→ Pratiche religiose da rispettare (facoltativo) → Animali in casa? → Preferenza per la cura
intima (facoltativo, spiegare perché lo chiediamo) → Vuoi aggiungere qualcosa? (testo libero)
→ I tuoi dati di contatto → Consenso al trattamento dei dati sulla salute (testo chiaro) →
Riepilogo modificabile → Invia.

Since #82 diet, cooking and religious practices share one screen; pets, smoking and driving
another.

## Rules
- Types from `@/lib/api/schema` only. Needs labels in Italian, no medical jargon.
- Base font ≥ 18 px, touch targets ≥ 44 px, contrast AA, works with keyboard and screen reader,
  `prefers-reduced-motion` respected, form state survives a page reload (sessionStorage).
  Beyond the tab only if the person chooses it, for 7 days (ADR 0008).
- Never ask for nationality, religion of the caregiver, or ethnicity.

## Files
`web/src/app/(famiglia)/**`, `web/src/components/family/**` (new), tests next to them.

## Acceptance criteria
- [ ] Payload validates against `CareRequestIn` (unit test).
- [ ] Each screen has exactly one question with a proper `<label>`/`<fieldset><legend>`.
- [ ] Reload keeps answers; "Indietro" never loses data.
- [ ] axe finds no serious violations on each step (Playwright + @axe-core/playwright, or
      vitest + jsdom + axe-core).
- [ ] lint, typecheck, test, build green.

# B3. Caregiver application web form

**Lane** B · **Depends on** none (B1 for the live submit) · **Wave** 1

## Goal
`/candidatura`: a multi-step form in Italian that produces a valid `CaregiverApplicationIn`
and posts it to `POST /caregivers/applications`.

## Steps
1. Dati personali (nome, cognome, data di nascita, genere, email, telefono, password).
2. Dove vivi e quanto ti sposti (comune with autocomplete from `GET /reference/municipalities`,
   raggio km, patente, auto).
3. Lingue (lingua + livello, at least one).
4. Competenze (`GET /reference/skills`, checkbox + anni di esperienza).
5. Qualifiche (optional list: tipo, ente, data, scadenza).
6. Disponibilità (tipo: convivenza/giorno/notte/a ore, giorni, orari, da quando).
7. Abitudini (cucina, diete), presentazione libera (max 2000), privacy checkbox.
8. Riepilogo → Invia → conferma "Ti contatteremo per un colloquio".

## Rules
- Types from `@/lib/api/schema` only (`components["schemas"]["CaregiverApplicationIn"]`).
- Client-side validation mirrors the schema; show server 422 errors next to fields.
- No field for nationality, religion or ethnicity.
- Accessible: labels, error summary, keyboard only, visible focus.

## Files
`web/src/app/(badante)/**`, `web/src/components/caregiver/**` (new), tests next to them.

## Acceptance criteria
- [ ] Payload built by the form validates against the schema (unit test with a sample).
- [ ] Each step blocks "Avanti" until valid; "Indietro" keeps data.
- [ ] 409 (email exists) shows a clear Italian message.
- [ ] `npm run lint && npm run typecheck && npm test && npm run build` green.

## Verify
With the API running and B1 merged: submit the form, see the caregiver in the DB as candidate.

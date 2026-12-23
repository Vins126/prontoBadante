/** What each row of the access log means. A test fails when the API writes an action not listed. */
export const AUDIT_ACTIONS: Record<string, string> = {
  "caregiver.viewed": "Ha aperto il profilo di una badante",
  "caregiver.applied": "Ha inviato una candidatura",
  "caregiver.reviewed": "Ha deciso su una badante",
  "caregiver.updated": "Ha modificato il profilo di una badante",
  "caregiver.skills_checked": "Ha controllato le competenze",
  "qualification.added": "Ha aggiunto una qualifica",
  "qualification.removed": "Ha tolto una qualifica",
  "qualification.document_added": "Ha caricato il documento di una qualifica",
  "qualification.document_refused": "Documento rifiutato dall'antivirus",
  "qualification.document_removed": "Ha tolto il documento di una qualifica",
  "qualification.document_viewed": "Ha aperto il documento di una qualifica",
  "qualification.verified": "Ha verificato una qualifica",
  "request.listed": "Ha aperto l'elenco delle richieste",
  "request.viewed": "Ha aperto una richiesta",
  "request.submitted": "Ha inviato una richiesta",
  "request.consent_confirmed": "Ha confermato il consenso",
  "request.amended": "Ha modificato una richiesta",
  "request.alternatives_viewed": "Ha visto le alternative",
  "request.caregiver_compared": "Ha chiesto perché una badante non è proposta",
  "request.family_contacted": "Ha sentito la famiglia",
  "request.diary_viewed": "Ha letto il diario di una richiesta",
  "request.note_added": "Ha scritto una nota",
  "request.note_deleted": "Ha cancellato una nota",
  "request.assigned": "Ha affidato una richiesta",
  "request.replacement_started": "Ha cercato una sostituta",
  "request.created_as_replacement": "Ha creato una richiesta di sostituzione",
  "request.closed": "Ha chiuso una richiesta",
  "request.cancelled": "Ha annullato una richiesta",
  "match.viewed": "Ha aperto una proposta",
  "match.decided": "Ha scelto una badante",
  "match.choice_undone": "Ha annullato la scelta",
  "match.caregiver_asked": "Ha chiesto alla badante",
  "match.caregiver_answered": "Risposta della badante",
  "match.sent": "Ha inviato la proposta",
  "match.family_accepted": "La famiglia ha detto sì dalla sua pagina",
  "match.outcome_recorded": "Risposta della famiglia registrata",
  "match.follow_up_recorded": "Ha registrato come va",
  "callback.requested": "Ha chiesto di essere richiamato",
  "callback.listed": "Ha visto chi è da richiamare",
  "callback.done": "Ha richiamato",
  "phone_draft.left": "Ha risposto all'assistente telefonico",
  "phone_draft.listed": "Ha visto le telefonate da completare",
  "phone_draft.viewed": "Ha letto le risposte di una telefonata",
  "phone_draft.discarded": "Ha eliminato le risposte di una telefonata",
  "phone_draft.completed": "Ha completato una telefonata",
  "todo.listed": "Ha visto le cose da fare",
  "family.otp_sent": "Codice inviato alla famiglia",
  "family.otp_verified": "Codice della famiglia corretto",
  "family.otp_failed": "Codice della famiglia sbagliato",
  "auth.login": "Tentativo di accesso",
  "auth.logout": "È uscito",
  "auth.totp_enabled": "Ha attivato il secondo codice",
  "auth.totp_verified": "Secondo codice corretto",
  "auth.totp_failed": "Secondo codice sbagliato",
  "auth.device_remembered": "Ha fatto ricordare un computer",
  "auth.devices_forgotten": "Ha dimenticato i suoi computer",
  "admin.devices_forgotten": "Ha dimenticato i computer di un account",
  "auth.password_reset_requested": "Richiesta di una nuova password",
  "auth.password_reset": "Ha cambiato la password",
  "admin.user_created": "Ha creato un account",
  "admin.user_disabled": "Ha disattivato un account",
  "admin.user_enabled": "Ha riattivato un account",
  "admin.totp_reset": "Ha azzerato il secondo codice di un account",
  "admin.weights_previewed": "Ha provato nuovi pesi",
  "admin.weights_created": "Ha cambiato i pesi dei criteri",
  "privacy.request_exported": "Ha copiato i dati di una famiglia",
  "privacy.caregiver_exported": "Ha copiato i dati di una badante",
  "privacy.request_erased": "Ha cancellato i dati di una famiglia",
  "privacy.caregiver_erased": "Ha cancellato i dati di una badante",
  "retention.request_erased": "Richiesta cancellata alla scadenza",
  "retention.application_erased": "Candidatura cancellata alla scadenza",
};

const KINDS: Record<string, string> = {
  family: "Una famiglia",
  caregiver: "Una badante",
  system: "Il sistema",
};

export function actorLabel(entry: { actor_name: string | null; actor_kind: string }): string {
  return entry.actor_name ?? KINDS[entry.actor_kind] ?? "Account cancellato";
}

/** The page about the row, when there is one. */
export function entityHref(entry: {
  action: string;
  entity_type: string;
  entity_id: string | null;
}): string | null {
  if (!entry.entity_id || entry.action.endsWith("_erased")) return null;
  if (entry.entity_type === "care_request") return `/operatore/richieste/${entry.entity_id}`;
  if (entry.entity_type === "caregiver") return `/operatore/badanti/${entry.entity_id}`;
  return null;
}

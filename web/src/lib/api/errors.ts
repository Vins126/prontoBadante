/**
 * Error handling utilities for API responses (RFC 9457 Problem and FastAPI validation errors).
 *
 * All UI-facing messages returned by this module are strictly in Italian: raw English API
 * `detail`, `title`, and Pydantic `msg` strings are preserved on `ApiError.detail`/`title`/`raw`
 * for logs only and never reach the UI.
 */

export interface ProblemBody {
  title?: string;
  detail?: unknown;
  issue?: string | null;
}

interface ValidationItem {
  loc?: Array<string | number>;
  msg?: string;
  type?: string;
  ctx?: Record<string, unknown>;
}

interface DetailMapping {
  message: string;
  field?: string;
}

const MAX_VALIDATION_ITEMS = 50;
const MAX_SUMMARY_ITEMS = 4;
const MAX_LOG_DETAIL_LENGTH = 500;

const LOC_ROOTS = new Set(["body", "query", "path", "header", "cookie"]);
const FORBIDDEN_KEYS = new Set(["__proto__", "constructor", "prototype"]);

/** Exact nested-path labels (without numeric indices) when parent context disambiguates a field. */
const PATH_LABELS: ReadonlyMap<string, string> = new Map([
  ["requester.first_name", "Nome del richiedente"],
  ["requester.last_name", "Cognome del richiedente"],
  ["requester.email", "Email del richiedente"],
  ["requester.phone", "Telefono del richiedente"],
  ["care_recipient.first_name", "Nome della persona assistita"],
  ["qualifications.type", "Tipo di qualifica"],
  ["availabilities.type", "Tipo di disponibilità"],
  ["weights.skills_fit", "Peso competenze"],
  ["weights.experience", "Peso esperienza"],
  ["weights.language", "Peso lingua"],
  ["weights.habits", "Peso abitudini e cucina"],
  ["weights.religious_respect", "Peso rispetto pratiche religiose"],
  ["weights.intimate_care_preference", "Peso cura intima"],
  ["weights.proximity", "Peso vicinanza"],
  ["weights.qualifications", "Peso qualifiche"],
]);

/** Leaf field labels in Italian across auth, family, caregiver, operator and admin schemas. */
const FIELD_LABELS: ReadonlyMap<string, string> = new Map([
  // Auth
  ["email", "Email"],
  ["password", "Password"],
  ["challenge_token", "Sessione di verifica"],
  ["code", "Codice di verifica"],
  // Caregiver
  ["first_name", "Nome"],
  ["last_name", "Cognome"],
  ["birth_date", "Data di nascita"],
  ["gender", "Genere"],
  ["phone", "Telefono"],
  ["municipality_code", "Comune"],
  ["address", "Indirizzo"],
  ["street", "Via"],
  ["house_number", "Numero civico"],
  ["max_distance_km", "Distanza massima (km)"],
  ["has_driving_license", "Patente di guida"],
  ["has_car", "Auto propria"],
  ["ok_with_pets", "Disponibilità con animali"],
  ["smoker", "Fumatore"],
  ["cooking_styles", "Stili di cucina"],
  ["diets_handled", "Diete gestite"],
  ["bio", "Presentazione"],
  ["languages", "Lingue"],
  ["language", "Lingua"],
  ["level", "Livello linguistico"],
  ["skills", "Competenze"],
  ["skill", "Competenza"],
  ["years_experience", "Anni di esperienza"],
  ["qualifications", "Qualifiche"],
  ["type", "Tipo"],
  ["title", "Titolo"],
  ["issuer", "Ente di rilascio"],
  ["issued_on", "Data di rilascio"],
  ["expires_on", "Data di scadenza"],
  ["availabilities", "Disponibilità"],
  ["schedule", "Orario"],
  ["weekdays", "Giorni della settimana"],
  ["start_time", "Orario di inizio"],
  ["end_time", "Orario di fine"],
  ["period", "Periodo"],
  ["start", "Data di inizio"],
  ["end", "Data di fine"],
  ["min_weeks", "Durata minima (settimane)"],
  ["max_weeks", "Durata massima (settimane)"],
  ["privacy_accepted", "Consenso privacy"],
  ["decision", "Decisione"],
  ["ccnl_level", "Livello CCNL"],
  ["note", "Note"],
  // Family / CareRequest
  ["requester", "Richiedente"],
  ["relationship_to_recipient", "Relazione con la persona assistita"],
  ["prefers_phone_call", "Preferenza di contatto telefonico"],
  ["care_recipient", "Persona assistita"],
  ["birth_year", "Anno di nascita"],
  ["functional_needs", "Bisogni di assistenza"],
  ["diet", "Dieta"],
  ["cooking_habits", "Abitudini in cucina"],
  ["religious_practices_to_respect", "Pratiche religiose da rispettare"],
  ["pets_at_home", "Animali in casa"],
  ["smoking_ok", "Fumo in casa"],
  ["care_type", "Tipo di assistenza"],
  ["private_room_available", "Stanza privata disponibile"],
  ["needs_driver", "Patente richiesta"],
  ["intimate_care_gender_preference", "Preferenza per la cura intima"],
  ["free_text", "Note aggiuntive"],
  ["consent_health_data", "Consenso ai dati sulla salute"],
  ["token", "Link di accesso"],
  // Matching / Operator
  ["candidate_id", "Candidata selezionata"],
  ["channel", "Canale di invio"],
  ["message_it", "Messaggio"],
  ["outcome", "Esito"],
  ["status", "Stato"],
  // Admin
  ["weights", "Pesi di valutazione"],
  ["full_name", "Nome e cognome"],
  ["role", "Ruolo"],
  // Query / Path params
  ["q", "Ricerca"],
  ["limit", "Limite di risultati"],
  ["page", "Pagina"],
  ["size", "Numero di risultati"],
  ["caregiver_id", "Identificativo badante"],
  ["qualification_id", "Identificativo qualifica"],
  ["request_id", "Identificativo richiesta"],
  ["match_id", "Identificativo proposta"],
  ["job_id", "Identificativo elaborazione"],
]);

/** One proposal at a time: another family may be about to answer (#85). */
export const CAREGIVER_RESERVED =
  "Questa badante è già stata scelta per un'altra richiesta. Scegline un'altra, oppure aspetta la risposta di quella famiglia.";

/** Her hours went to another family (#99). */
export const CAREGIVER_HOURS_TAKEN =
  "In questi orari la badante lavora già con un'altra famiglia. Scegline un'altra.";

/** Known service-level 422 string `detail` values (normalized lowercase) -> Italian message + field. */
const DETAIL_422_EXACT: ReadonlyMap<string, DetailMapping> = new Map([
  [
    "privacy_accepted must be true",
    {
      field: "privacy_accepted",
      message: "È necessario accettare l'informativa sulla privacy per inviare la candidatura.",
    },
  ],
  [
    "consent_health_data must be true",
    {
      field: "consent_health_data",
      message:
        "È necessario accettare il consenso al trattamento dei dati sulla salute per inviare la richiesta.",
    },
  ],
  [
    "caregiver must be at least 18 years old",
    {
      field: "birth_date",
      message: "Per candidarti devi avere almeno 18 anni.",
    },
  ],
  [
    "languages must not contain duplicates",
    {
      field: "languages",
      message: "Non inserire la stessa lingua più volte.",
    },
  ],
  [
    "skills must not contain duplicates",
    {
      field: "skills",
      message: "Non selezionare la stessa competenza più volte.",
    },
  ],
  [
    "unknown municipality_code",
    {
      field: "municipality_code",
      message: "Il comune selezionato non è valido.",
    },
  ],
  [
    "municipality_code does not exist",
    {
      field: "municipality_code",
      message: "Il comune selezionato non è valido.",
    },
  ],
  [
    "address is not in the municipality",
    {
      field: "municipality_code",
      message: "L'indirizzo non corrisponde al comune. Cercalo di nuovo.",
    },
  ],
  [
    "live_in availability must not have end_time",
    {
      field: "end_time",
      message: "Per l'assistenza in convivenza non va indicato un orario di fine.",
    },
  ],
  [
    "end_time must be empty for live-in care",
    {
      field: "end_time",
      message: "Per l'assistenza in convivenza non va indicato un orario di fine.",
    },
  ],
  [
    "non-live-in availability must have end_time",
    {
      field: "end_time",
      message: "Indica l'orario di fine per questo tipo di assistenza.",
    },
  ],
  [
    "end_time is required unless care is live-in",
    {
      field: "end_time",
      message: "Indica l'orario di fine per questo tipo di assistenza.",
    },
  ],
  [
    "non-live-in availability must have start_time",
    {
      field: "start_time",
      message: "Indica l'orario di inizio per questo tipo di assistenza.",
    },
  ],
  [
    "start_time is required unless care is live-in",
    {
      field: "start_time",
      message: "Indica l'orario di inizio per questo tipo di assistenza.",
    },
  ],
  [
    "start_time and end_time must differ",
    {
      field: "end_time",
      message: "L'orario di inizio e quello di fine devono essere diversi.",
    },
  ],
  [
    "available_until must not be before available_from",
    {
      field: "end",
      message: "La data di fine non può essere precedente alla data di inizio.",
    },
  ],
  [
    "period end must not be before period start",
    {
      field: "end",
      message: "La data di fine non può essere precedente alla data di inizio.",
    },
  ],
  [
    "max_weeks must not be less than min_weeks",
    {
      field: "max_weeks",
      message: "La durata massima non può essere inferiore alla durata minima.",
    },
  ],
  [
    "only operator and admin accounts can be created here",
    {
      field: "role",
      message: "Da qui puoi creare solo operatori e amministratori.",
    },
  ],
  [
    "password must not be blank",
    {
      field: "password",
      message: "La password non può essere fatta solo di spazi.",
    },
  ],
  [
    "password must be at most 128 characters",
    {
      field: "password",
      message: "La password può contenere al massimo 128 caratteri.",
    },
  ],
  [
    "full_name must be 1 to 120 characters",
    {
      field: "full_name",
      message: "Il nome deve contenere da 1 a 120 caratteri.",
    },
  ],
  [
    "message_it is required for email",
    {
      field: "message_it",
      message: "Scrivi il messaggio per la famiglia.",
    },
  ],
  [
    "period.start must be today or later",
    {
      field: "start",
      message: "La data di inizio deve essere oggi o una data futura.",
    },
  ],
  [
    "private_room_available is required for live-in care",
    {
      field: "private_room_available",
      message: "Per l'assistenza in convivenza indica se è disponibile una stanza privata.",
    },
  ],
]);

export function statusFallbackMessage(status: number): string {
  switch (status) {
    case 0:
      return "Impossibile contattare il server. Controlla la connessione e riprova.";
    case 400:
      return "Richiesta non valida. Controlla i dati inseriti.";
    case 401:
      return "Credenziali non valide o sessione scaduta.";
    case 403:
      return "Non hai i permessi per eseguire questa operazione.";
    case 404:
      return "Risorsa non trovata.";
    case 409:
      return "Operazione non consentita nello stato attuale.";
    case 413:
      return "Il contenuto inviato è troppo grande.";
    case 422:
      return "Alcuni campi non sono validi. Controlla i dati inseriti.";
    case 429:
      return "Troppi tentativi. Attendi qualche minuto e riprova.";
    case 501:
      return "Funzionalità non ancora disponibile sul server.";
    case 503:
      return "Servizio temporaneamente non disponibile. Riprova tra qualche istante.";
    default:
      if (Number.isFinite(status) && status >= 500 && status < 600) {
        return "Errore interno del server. Riprova tra qualche istante.";
      }
      return "Si è verificato un errore imprevisto. Riprova.";
  }
}

function finiteNonNegativeInt(value: unknown): number | null {
  return typeof value === "number" && Number.isInteger(value) && value >= 0 ? value : null;
}

function finiteNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function sanitizeLogDetail(text: string): string | undefined {
  const cleaned = text.replace(/\0/g, "").trim();
  if (!cleaned) {
    return undefined;
  }
  return cleaned.length > MAX_LOG_DETAIL_LENGTH
    ? `${cleaned.slice(0, MAX_LOG_DETAIL_LENGTH)}…`
    : cleaned;
}

/**
 * Strips leading FastAPI location roots (`body`, `query`, `path`, `header`, `cookie`) and returns:
 * - `fieldKey`: dotted key used in `extractFieldErrors` (e.g. `email`, `requester.first_name`)
 * - `namedSegments`: string-only path segments (used for Italian label/message lookup)
 */
function parseLoc(loc: unknown): { fieldKey: string; namedSegments: string[] } {
  if (!Array.isArray(loc) || loc.length === 0) {
    return { fieldKey: "", namedSegments: [] };
  }

  const rawSegments: Array<string | number> = [];
  for (const part of loc) {
    if (typeof part === "string" || (typeof part === "number" && Number.isFinite(part))) {
      rawSegments.push(part);
    }
  }
  if (rawSegments.length === 0) {
    return { fieldKey: "", namedSegments: [] };
  }

  const first = rawSegments[0];
  const segments =
    typeof first === "string" && LOC_ROOTS.has(first) ? rawSegments.slice(1) : rawSegments;

  const keyParts: string[] = [];
  const namedSegments: string[] = [];
  for (const seg of segments) {
    const str = String(seg);
    if (FORBIDDEN_KEYS.has(str)) {
      return { fieldKey: "", namedSegments: [] };
    }
    keyParts.push(str);
    if (typeof seg === "string" && !/^\d+$/.test(seg)) {
      namedSegments.push(seg);
    }
  }

  return {
    fieldKey: keyParts.join("."),
    namedSegments,
  };
}

function resolveFieldLabel(namedSegments: string[]): string | undefined {
  if (namedSegments.length === 0) {
    return undefined;
  }
  const fullPath = namedSegments.join(".");
  const exactPath = PATH_LABELS.get(fullPath);
  if (exactPath) {
    return exactPath;
  }
  if (namedSegments[0] === "weights") {
    return FIELD_LABELS.get("weights");
  }
  const leaf = namedSegments[namedSegments.length - 1];
  return FIELD_LABELS.get(leaf);
}

function translateValidationItem(item: ValidationItem, namedSegments: string[]): string {
  const type = typeof item.type === "string" ? item.type : "";
  const msg = typeof item.msg === "string" ? item.msg : "";
  const ctx = item.ctx && typeof item.ctx === "object" ? item.ctx : undefined;
  const leaf = namedSegments.length > 0 ? namedSegments[namedSegments.length - 1] : "";

  if (type === "json_invalid") {
    return "Formato della richiesta non valido.";
  }

  if (/nul character/i.test(msg)) {
    return "Contiene caratteri non validi.";
  }

  if (leaf === "privacy_accepted" || leaf === "consent_health_data") {
    if (type === "missing" || type === "bool_parsing" || type === "bool_type") {
      return "È necessario accettare il consenso per proseguire.";
    }
  }

  if (leaf === "email" && (type === "value_error" || /email/i.test(msg))) {
    return "Inserisci un indirizzo email valido.";
  }

  if (type === "string_pattern_mismatch") {
    switch (leaf) {
      case "phone":
        return "Inserisci un numero di telefono valido.";
      case "code":
        return "Inserisci un codice numerico di 6 cifre.";
      case "municipality_code":
        return "Seleziona un comune valido.";
      case "language":
      case "languages":
        return "Seleziona una lingua valida.";
      default:
        return "Formato non valido.";
    }
  }

  if (type === "too_short") {
    switch (leaf) {
      case "languages":
        return "Seleziona almeno una lingua.";
      case "functional_needs":
        return "Seleziona almeno un bisogno di assistenza.";
      case "weekdays":
        return "Seleziona almeno un giorno della settimana.";
      case "availabilities":
        return "Indica almeno una disponibilità.";
      default: {
        const min = finiteNonNegativeInt(ctx?.min_length);
        if (min !== null && min > 1) {
          return `Seleziona almeno ${min} elementi.`;
        }
        return "Seleziona almeno un elemento.";
      }
    }
  }

  if (leaf === "weekdays" && (type === "greater_than_equal" || type === "less_than_equal")) {
    return "Seleziona giorni della settimana validi.";
  }

  switch (type) {
    case "duplicate_weekday":
      return "Seleziona ogni giorno una sola volta.";
    case "invalid_expiry":
      return "La data di scadenza non può precedere la data di rilascio.";
    case "missing":
      return "Campo obbligatorio.";
    case "string_too_short": {
      const min = finiteNonNegativeInt(ctx?.min_length);
      if (min === 1) {
        return "Campo obbligatorio.";
      }
      if (min !== null && min > 1) {
        return `Deve contenere almeno ${min} caratteri.`;
      }
      return "Valore troppo corto.";
    }
    case "string_too_long": {
      const max = finiteNonNegativeInt(ctx?.max_length);
      if (max !== null) {
        return `Può contenere al massimo ${max} caratteri.`;
      }
      return "Valore troppo lungo.";
    }
    case "string_type":
      return "Inserisci un testo valido.";
    case "too_long": {
      const max = finiteNonNegativeInt(ctx?.max_length);
      if (max !== null) {
        return `Puoi selezionare al massimo ${max} elementi.`;
      }
      return "Troppi elementi selezionati.";
    }
    case "greater_than_equal": {
      const ge = finiteNumber(ctx?.ge);
      return ge !== null ? `Deve essere almeno ${ge}.` : "Valore troppo basso.";
    }
    case "less_than_equal": {
      const le = finiteNumber(ctx?.le);
      return le !== null ? `Deve essere al massimo ${le}.` : "Valore troppo alto.";
    }
    case "greater_than": {
      const gt = finiteNumber(ctx?.gt);
      return gt !== null ? `Deve essere maggiore di ${gt}.` : "Valore troppo basso.";
    }
    case "less_than": {
      const lt = finiteNumber(ctx?.lt);
      return lt !== null ? `Deve essere minore di ${lt}.` : "Valore troppo alto.";
    }
    case "int_parsing":
    case "int_type":
    case "int_from_float":
      return "Inserisci un numero intero valido.";
    case "float_parsing":
    case "float_type":
    case "decimal_parsing":
    case "decimal_type":
    case "finite_number":
      return "Inserisci un numero valido.";
    case "bool_parsing":
    case "bool_type":
      return "Valore non valido.";
    case "date_parsing":
    case "date_from_datetime_parsing":
    case "date_from_datetime_inexact":
    case "date_type":
    case "date_past":
    case "date_future":
      return "Inserisci una data valida.";
    case "time_parsing":
    case "time_type":
      return "Inserisci un orario valido.";
    case "datetime_parsing":
    case "datetime_from_date_parsing":
    case "datetime_type":
      return "Inserisci data e ora valide.";
    case "enum":
    case "literal_error":
      return "Seleziona un'opzione valida.";
    case "uuid_parsing":
    case "uuid_type":
      return "Identificativo non valido.";
    case "extra_forbidden":
      return "Campo non consentito.";
    case "list_type":
    case "dict_type":
      return "Formato dei dati non valido.";
    default:
      return "Valore non valido.";
  }
}

function matchStringDetail(rawDetail: string, status: number): DetailMapping | null {
  const normalized = rawDetail.replace(/\0/g, "").trim().toLowerCase();
  if (!normalized) {
    return null;
  }

  if (status === 401) {
    if (normalized === "invalid email or password") {
      return { message: "Email o password non corretti." };
    }
    if (normalized.includes("totp") || normalized.includes("otp")) {
      return { message: "Codice di verifica non valido o scaduto." };
    }
    if (normalized.includes("magic") || normalized.includes("family token")) {
      return {
        message: "Il link di accesso non è valido o è scaduto. Richiedine uno nuovo.",
      };
    }
    return null;
  }

  if (status === 403) {
    if (normalized.includes("totp")) {
      return { message: "Configura l'autenticazione a due fattori (2FA) per continuare." };
    }
    return null;
  }

  if (status === 404) {
    if (normalized === "caregiver profile not found") {
      return { message: "Profilo badante non trovato." };
    }
    return null;
  }

  if (status === 409) {
    if (normalized.includes("matching needs in_review or proposed")) {
      return {
        message: "Il matching si può avviare solo su una richiesta in revisione o già proposta.",
      };
    }
    if (normalized.startsWith("caregiver is already chosen for another request")) {
      return { message: CAREGIVER_RESERVED };
    }
    if (normalized.startsWith("caregiver already works in these hours")) {
      return { message: CAREGIVER_HOURS_TAKEN };
    }
    if (normalized === "another admin has to change this account") {
      return { message: "Non puoi farlo sul tuo account: chiedi a un altro amministratore." };
    }
    if (normalized === "close the request before erasing it") {
      return { message: "Prima chiudi la richiesta, poi cancella i dati." };
    }
    if (normalized === "a replacement is already being looked for") {
      return { message: "C'è già una sostituzione in corso per questa richiesta." };
    }
    if (normalized === "the placement has ended: the replacement is permanent") {
      return { message: "Il rapporto è finito: la nuova badante può essere solo definitiva." };
    }
    if (normalized === "the new operator has no active staff account") {
      return { message: "L'account di questo operatore non è più attivo. Scegline un altro." };
    }
    if (normalized === "caregiver is placed with a family") {
      return {
        message: "La badante lavora con una famiglia: prima registra la fine del rapporto.",
      };
    }
    if (normalized === "caregiver is in an open proposal") {
      return {
        message: "La badante è in una proposta aperta: prima chiudila o scegline un'altra.",
      };
    }
    if (normalized === "the document of a verified qualification cannot change") {
      return {
        message:
          "Questa qualifica è già verificata. Per un documento nuovo aggiungi una qualifica.",
      };
    }
    if (normalized.startsWith("last verified main qualification")) {
      return {
        message:
          "È la tua unica qualifica principale verificata. Aggiungi prima quella nuova e falla controllare da un operatore.",
      };
    }
    if (normalized.startsWith("caregiver has no main qualification")) {
      return {
        message:
          "Per attivare la badante serve almeno una qualifica principale verificata e non scaduta.",
      };
    }
    if (
      normalized === "email already registered" ||
      (normalized.includes("email") && normalized.includes("already"))
    ) {
      return {
        field: "email",
        message: "Questo indirizzo email è già registrato.",
      };
    }
    return null;
  }

  if (status === 503) {
    if (normalized === "documents cannot be checked now") {
      return {
        message:
          "Ora non riusciamo a controllare i file. Riprova più tardi, o porta il documento all'incontro.",
      };
    }
  }
  if (status === 422 || status === 0) {
    if (normalized.startsWith("document must be a pdf")) {
      return { message: "Il file deve essere una foto (JPEG o PNG) o un PDF non rovinato." };
    }
    if (normalized === "document refused by the virus scanner") {
      return { message: "Il controllo antivirus ha rifiutato questo file. Prova con una foto." };
    }
    const exact = DETAIL_422_EXACT.get(normalized);
    if (exact) {
      return exact;
    }
    if (normalized.startsWith("qualification issuer and title:")) {
      return {
        field: "qualifications",
        message: "L'ente e il titolo della qualifica possono contenere al massimo 200 caratteri.",
      };
    }
    if (normalized.startsWith("cooking_styles items must be at most")) {
      return {
        field: "cooking_styles",
        message: "Ogni stile di cucina può contenere al massimo 40 caratteri.",
      };
    }
    if (normalized.includes("ccnl_level")) {
      return {
        field: "ccnl_level",
        message: "Seleziona il livello CCNL per approvare la candidatura.",
      };
    }
    if (normalized.includes("weight") || normalized.includes("criteria")) {
      return {
        field: "weights",
        message: "I pesi devono essere numeri non negativi e la loro somma deve essere 100%.",
      };
    }
    if (
      status === 0 &&
      (normalized === "email already registered" ||
        (normalized.includes("email") && normalized.includes("already")))
    ) {
      return {
        field: "email",
        message: "Questo indirizzo email è già registrato.",
      };
    }
  }

  return null;
}

function summarizeValidationForLog(items: unknown[]): string | undefined {
  const parts: string[] = [];
  const limit = Math.min(items.length, MAX_VALIDATION_ITEMS);
  for (let i = 0; i < limit; i += 1) {
    const item = items[i];
    if (!item || typeof item !== "object") {
      continue;
    }
    const { loc, type, msg } = item as ValidationItem;
    const { fieldKey } = parseLoc(loc);
    const label = fieldKey || "body";
    const reason =
      typeof type === "string" && type.trim()
        ? type.trim()
        : typeof msg === "string" && msg.trim()
          ? msg.trim()
          : "invalid";
    // Never include `item.input` in logs: it may contain passwords, emails or health-related text.
    parts.push(`${label}: ${reason}`);
  }
  return parts.length > 0 ? sanitizeLogDetail(parts.join("; ")) : undefined;
}

/**
 * Extracts Italian per-field error messages from FastAPI 422 validation arrays or known
 * domain-level error payloads. Raw English `msg` / `detail` strings are never returned.
 */
export function extractFieldErrors(error: unknown, status?: number): Record<string, string> {
  if (error instanceof ApiError) {
    return { ...error.fieldErrors };
  }
  if (!error || typeof error !== "object") {
    return {};
  }
  if (status !== undefined && status !== 0 && status !== 400 && status !== 409 && status !== 422) {
    return {};
  }
  const detail = (error as ProblemBody).detail;

  if (typeof detail === "string") {
    const mapped = matchStringDetail(detail, status ?? 0);
    if (mapped?.field && !FORBIDDEN_KEYS.has(mapped.field)) {
      return { [mapped.field]: mapped.message };
    }
    return {};
  }

  if (!Array.isArray(detail) || status === 409) {
    return {};
  }

  const fields: Record<string, string> = {};
  const limit = Math.min(detail.length, MAX_VALIDATION_ITEMS);
  for (let i = 0; i < limit; i += 1) {
    const rawItem = detail[i];
    if (!rawItem || typeof rawItem !== "object") {
      continue;
    }
    const item = rawItem as ValidationItem;
    const { fieldKey, namedSegments } = parseLoc(item.loc);
    if (!fieldKey || Object.hasOwn(fields, fieldKey)) {
      continue;
    }
    fields[fieldKey] = translateValidationItem(item, namedSegments);
  }
  return fields;
}

/**
 * Maps an API error payload and HTTP status to an Italian message safe to display in the UI.
 * Raw English API strings (`detail`, `title`, Pydantic `msg`, or unmapped field names) never leak.
 */
export function extractProblemMessage(error: unknown, status = 0): string {
  if (error instanceof ApiError) {
    return error.message;
  }

  if (typeof error === "string") {
    const mapped = status !== 0 ? matchStringDetail(error, status) : null;
    return mapped ? mapped.message : statusFallbackMessage(status);
  }

  if (error && typeof error === "object") {
    const body = error as ProblemBody;

    if (Array.isArray(body.detail) && (status === 422 || status === 400 || status === 0)) {
      const summaries: string[] = [];
      const seen = new Set<string>();
      let sawJsonInvalid = false;
      const limit = Math.min(body.detail.length, MAX_VALIDATION_ITEMS);

      for (let i = 0; i < limit; i += 1) {
        const rawItem = body.detail[i];
        if (!rawItem || typeof rawItem !== "object") {
          continue;
        }
        const item = rawItem as ValidationItem;
        if (item.type === "json_invalid") {
          sawJsonInvalid = true;
          continue;
        }
        const { namedSegments } = parseLoc(item.loc);
        const label = resolveFieldLabel(namedSegments);
        if (!label) {
          continue;
        }
        const message = translateValidationItem(item, namedSegments);
        const entry = `${label}: ${message}`;
        if (!seen.has(entry)) {
          seen.add(entry);
          summaries.push(entry);
        }
      }

      if (summaries.length > 0) {
        if (summaries.length <= MAX_SUMMARY_ITEMS) {
          return summaries.join(" ");
        }
        return statusFallbackMessage(422);
      }
      if (sawJsonInvalid) {
        return "Formato della richiesta non valido.";
      }
      return statusFallbackMessage(status || 422);
    }

    if (typeof body.detail === "string") {
      const mapped = status !== 0 ? matchStringDetail(body.detail, status) : null;
      if (mapped) {
        return mapped.message;
      }
    }
  }

  return statusFallbackMessage(status);
}

export class ApiError extends Error {
  readonly status: number;
  readonly title?: string;
  readonly detail?: string;
  readonly fieldErrors: Record<string, string>;
  readonly raw: unknown;

  constructor(
    message: string,
    options: {
      status: number;
      title?: string;
      detail?: string;
      fieldErrors?: Record<string, string>;
      raw?: unknown;
    },
  ) {
    super(message);
    this.name = "ApiError";
    this.status = options.status;
    this.title = options.title;
    this.detail = options.detail;
    this.fieldErrors = options.fieldErrors ?? {};
    this.raw = options.raw;
  }
}

export function toApiError(error: unknown, response?: Response): ApiError {
  if (error instanceof ApiError) {
    return error;
  }
  const status = response?.status ?? 0;
  const body =
    error && typeof error === "object" && !(error instanceof Error)
      ? (error as ProblemBody)
      : undefined;

  const title = typeof body?.title === "string" ? sanitizeLogDetail(body.title) : undefined;
  let detail: string | undefined;
  if (typeof body?.detail === "string") {
    detail = sanitizeLogDetail(body.detail);
  } else if (Array.isArray(body?.detail)) {
    detail = summarizeValidationForLog(body.detail);
  } else if (typeof error === "string") {
    detail = sanitizeLogDetail(error);
  } else if (error instanceof Error) {
    detail = sanitizeLogDetail(error.message);
  }

  const fieldErrors = extractFieldErrors(error, status);
  const message = extractProblemMessage(error, status);

  return new ApiError(message, {
    status,
    title,
    detail,
    fieldErrors,
    raw: error,
  });
}

export interface OpenApiResult<T> {
  data?: T;
  error?: unknown;
  response: Response;
}

/**
 * Unwraps an `openapi-fetch` result that returns JSON data, throwing `ApiError` on failure.
 */
export function unwrap<T>(result: OpenApiResult<T>): T {
  if (!result.response.ok || result.error !== undefined) {
    throw toApiError(result.error, result.response);
  }
  return result.data as T;
}

/**
 * Unwraps an `openapi-fetch` result for 204 No Content endpoints, throwing `ApiError` on failure.
 */
export function unwrapVoid(result: OpenApiResult<unknown>): void {
  if (!result.response.ok || result.error !== undefined) {
    throw toApiError(result.error, result.response);
  }
}

export function isUnauthorizedError(error: unknown): boolean {
  return error instanceof ApiError && error.status === 401;
}

export function isForbiddenError(error: unknown): boolean {
  return error instanceof ApiError && error.status === 403;
}

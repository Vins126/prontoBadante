/** Italian labels and plain-language formatters for care requests (spec E2). */
import { formatStreet, type AddressIn } from "@/components/address/address";
import type { components } from "@/lib/api/schema";

export type CareRequestSummary = components["schemas"]["CareRequestSummary"];
export type CareRequestOut = components["schemas"]["CareRequestOut"];
export type RequestStatus = CareRequestSummary["status"];
export type AvailabilityType = CareRequestSummary["care_type"];
export type FunctionalNeed = CareRequestOut["care_recipient"]["functional_needs"][number];
export type Diet = NonNullable<CareRequestOut["care_recipient"]["diet"]>[number];
export type Relationship = CareRequestOut["requester"]["relationship_to_recipient"];
export type Gender = NonNullable<CareRequestOut["intimate_care_gender_preference"]>;

export type RequestGroup = keyof components["schemas"]["RequestGroupCounts"];

/** The queue by what to do next, in the order of the work. The API maps statuses to groups. */
export const REQUEST_GROUPS: readonly RequestGroup[] = [
  "to_call",
  "to_match",
  "to_choose",
  "waiting_family",
  "closed",
];

export const requestGroupLabel: Record<RequestGroup, string> = {
  to_call: "Da chiamare",
  to_match: "Pronte per la ricerca",
  to_choose: "Badante da scegliere",
  waiting_family: "In attesa della famiglia",
  closed: "Concluse",
};

export const nextActionLabel: Record<RequestStatus, string> = {
  submitted: "Chiama la famiglia",
  in_review: "Cerca le badanti",
  matching: "Segui la ricerca",
  proposed: "Scegli la badante",
  outcome_sent: "Registra la risposta",
  placed: "Apri",
  closed: "Apri",
  cancelled: "Apri",
};

export const availabilityTypeLabel: Record<AvailabilityType, string> = {
  live_in: "Convivenza",
  day: "Diurna",
  night: "Notturna",
  hourly: "A ore",
};

const careTypeInSentence: Record<AvailabilityType, string> = {
  live_in: "in convivenza",
  day: "di giorno",
  night: "di notte",
  hourly: "a ore",
};

export const functionalNeedLabel: Record<FunctionalNeed, string> = {
  personal_hygiene: "Igiene personale",
  dressing: "Vestizione",
  transfers: "Trasferimenti (letto/sedia)",
  walking_support: "Supporto alla deambulazione",
  feeding: "Supporto ai pasti",
  medication_reminders: "Promemoria farmaci",
  night_supervision: "Sorveglianza notturna",
  cognitive_support: "Supporto cognitivo e orientamento",
  household: "Cura della casa",
  cooking: "Preparazione pasti",
  shopping_errands: "Spesa e commissioni",
  accompaniment: "Accompagnamento",
  companionship: "Compagnia",
};

export const dietLabel: Record<Diet, string> = {
  vegetarian: "Vegetariana",
  vegan: "Vegana",
  no_pork: "Senza carne di maiale",
  halal: "Halal",
  kosher: "Kosher",
  gluten_free: "Senza glutine",
  diabetic: "Per diabete",
  low_salt: "Povera di sale",
  soft_food: "Cibi morbidi o frullati",
};

export const relationshipLabel: Record<Relationship, string> = {
  self: "Persona stessa",
  child: "Figlio / Figlia",
  spouse: "Coniuge",
  relative: "Altro familiare",
  friend: "Amico / Amica",
  social_worker: "Assistente sociale",
  other: "Altro",
};

export const genderLabel: Record<Gender, string> = {
  female: "Donna",
  male: "Uomo",
  other: "Altro",
};

const LANGUAGE_FALLBACK: Readonly<Record<string, string>> = {
  it: "Italiano",
  en: "Inglese",
  ro: "Romeno",
  uk: "Ucraino",
  es: "Spagnolo",
  fr: "Francese",
  de: "Tedesco",
  ar: "Arabo",
  pl: "Polacco",
  ru: "Russo",
  pt: "Portoghese",
  bg: "Bulgaro",
  sq: "Albanese",
  zh: "Cinese",
};

const WEEKDAY_SHORT: Readonly<Record<number, string>> = {
  1: "Lun",
  2: "Mar",
  3: "Mer",
  4: "Gio",
  5: "Ven",
  6: "Sab",
  7: "Dom",
};

const STATUS_BADGE_CLASSES: Record<RequestStatus, string> = {
  submitted: "border-amber-300 bg-amber-100 text-amber-950",
  in_review: "border-sky-300 bg-sky-100 text-sky-950",
  matching: "border-indigo-300 bg-indigo-100 text-indigo-950",
  proposed: "border-emerald-300 bg-emerald-100 text-emerald-950",
  outcome_sent: "border-teal-300 bg-teal-100 text-teal-950",
  placed: "border-emerald-700 bg-emerald-700 text-white",
  closed: "border-border bg-muted text-foreground",
  cancelled: "border-destructive/30 bg-destructive/10 text-destructive",
};

export function statusBadgeClassName(status: RequestStatus): string {
  return STATUS_BADGE_CLASSES[status];
}

export function shortRequestCode(id: string): string {
  return id.slice(0, 8).toUpperCase();
}

export function municipalityLabel(name: string): string {
  return name?.trim() || "Non disponibile";
}

/** Staff views: the full address when the form has it, otherwise the municipality. */
export function staffAddress(address: AddressIn | null | undefined, municipality: string): string {
  const town = municipalityLabel(municipality);
  if (!address) return town;
  return `${formatStreet(address)}, ${address.postal_code ? `${address.postal_code} ` : ""}${town}`;
}

export function languageLabel(code: string): string {
  const normalized = code.trim().toLowerCase();
  if (LANGUAGE_FALLBACK[normalized]) {
    return LANGUAGE_FALLBACK[normalized];
  }
  try {
    const names = new Intl.DisplayNames(["it"], { type: "language" });
    const display = names.of(normalized);
    if (display) {
      return display.charAt(0).toUpperCase() + display.slice(1);
    }
  } catch {
    // Fall back to uppercase code below.
  }
  return normalized.toUpperCase();
}

export function formatWeekdays(weekdays: readonly number[]): string {
  const uniqueSorted = Array.from(new Set(weekdays))
    .filter((d) => d >= 1 && d <= 7)
    .sort((a, b) => a - b);

  if (uniqueSorted.length === 0) {
    return "Giorni non indicati";
  }
  if (uniqueSorted.length === 7) {
    return "Tutti i giorni (Lun–Dom)";
  }
  const contiguous =
    uniqueSorted.length >= 3 &&
    uniqueSorted.every((day, idx) => idx === 0 || day === uniqueSorted[idx - 1] + 1);
  if (contiguous) {
    return `${WEEKDAY_SHORT[uniqueSorted[0]]}–${WEEKDAY_SHORT[uniqueSorted[uniqueSorted.length - 1]]}`;
  }
  return uniqueSorted.map((d) => WEEKDAY_SHORT[d]).join(", ");
}

export function formatTime(value: string | null | undefined): string | null {
  if (!value) return null;
  const match = /^(\d{2}):(\d{2})/.exec(value.trim());
  return match ? `${match[1]}:${match[2]}` : value;
}

export function formatTimeRange(
  startTime: string | null | undefined,
  endTime: string | null | undefined,
): string | null {
  const start = formatTime(startTime);
  const end = formatTime(endTime);
  if (start && end) return `${start} – ${end}`;
  if (start) return `dalle ${start}`;
  if (end) return `fino alle ${end}`;
  return null;
}

export function formatDateIt(isoDate: string): string {
  const dateOnly = /^(\d{4})-(\d{2})-(\d{2})$/.exec(isoDate.trim());
  if (dateOnly) {
    const utcDate = new Date(
      Date.UTC(Number(dateOnly[1]), Number(dateOnly[2]) - 1, Number(dateOnly[3])),
    );
    return new Intl.DateTimeFormat("it-IT", {
      day: "numeric",
      month: "long",
      year: "numeric",
      timeZone: "UTC",
    }).format(utcDate);
  }
  const parsed = new Date(isoDate);
  if (Number.isNaN(parsed.getTime())) {
    return isoDate;
  }
  return new Intl.DateTimeFormat("it-IT", {
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "Europe/Rome",
  }).format(parsed);
}

export function formatDateTimeIt(isoDateTime: string): string {
  const parsed = new Date(isoDateTime);
  if (Number.isNaN(parsed.getTime())) {
    return "Data non disponibile";
  }
  return new Intl.DateTimeFormat("it-IT", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "Europe/Rome",
  }).format(parsed);
}

export function formatRequestAge(createdAtIso: string, now: Date = new Date()): string {
  const created = new Date(createdAtIso);
  if (Number.isNaN(created.getTime())) {
    return "Data non disponibile";
  }
  const diffMs = now.getTime() - created.getTime();
  if (diffMs < 60 * 1000) {
    return "Poco fa";
  }
  const diffMinutes = Math.floor(diffMs / (60 * 1000));
  if (diffMinutes < 60) {
    return diffMinutes === 1 ? "1 minuto fa" : `${diffMinutes} minuti fa`;
  }
  const diffHours = Math.floor(diffMinutes / 60);
  if (diffHours < 24) {
    return diffHours === 1 ? "1 ora fa" : `${diffHours} ore fa`;
  }
  const diffDays = Math.floor(diffHours / 24);
  if (diffDays < 14) {
    return diffDays === 1 ? "1 giorno fa" : `${diffDays} giorni fa`;
  }
  const diffWeeks = Math.floor(diffDays / 7);
  if (diffDays < 60) {
    return diffWeeks === 1 ? "1 settimana fa" : `${diffWeeks} settimane fa`;
  }
  const diffMonths = Math.floor(diffDays / 30);
  return diffMonths === 1 ? "1 mese fa" : `${diffMonths} mesi fa`;
}

export function buildRequestHighlights(request: CareRequestOut, now: Date = new Date()): string[] {
  const recipient = request.care_recipient;
  const approxAge = now.getUTCFullYear() - recipient.birth_year;
  const agePart =
    approxAge > 0 && approxAge < 130
      ? `circa ${approxAge} anni (nato/a nel ${recipient.birth_year})`
      : `nato/a nel ${recipient.birth_year}`;

  const highlights: string[] = [
    `Persona assistita: ${recipient.first_name}, ${agePart}. Comune: ${municipalityLabel(request.municipality_name)}.`,
  ];

  const timeRange = formatTimeRange(request.schedule.start_time, request.schedule.end_time);
  const scheduleSummary = timeRange
    ? `${formatWeekdays(request.schedule.weekdays)}, ${timeRange}`
    : formatWeekdays(request.schedule.weekdays);
  const periodSummary = request.period.end
    ? `dal ${formatDateIt(request.period.start)} al ${formatDateIt(request.period.end)}`
    : `dal ${formatDateIt(request.period.start)} (a tempo indeterminato)`;
  highlights.push(
    `Assistenza ${careTypeInSentence[request.care_type]} (${scheduleSummary}), ${periodSummary}.`,
  );

  if (recipient.functional_needs.length > 0) {
    const needsText = recipient.functional_needs
      .map((need) => functionalNeedLabel[need].toLowerCase())
      .join(", ");
    highlights.push(`Bisogni di assistenza: ${needsText}.`);
  }

  if (recipient.languages.length > 0) {
    const langs = recipient.languages.map((code) => languageLabel(code).toLowerCase()).join(", ");
    highlights.push(`Lingue parlate: ${langs}.`);
  }

  const notes: string[] = [];
  if (request.care_type === "live_in" && request.private_room_available !== null) {
    notes.push(
      request.private_room_available
        ? "stanza privata disponibile"
        : "stanza privata non disponibile",
    );
  }
  if (request.needs_driver) {
    notes.push("patente di guida richiesta");
  }
  if (recipient.pets_at_home) {
    notes.push("animali domestici in casa");
  }
  if (recipient.smoking_ok) {
    notes.push("fumo consentito");
  }
  if (request.intimate_care_gender_preference) {
    notes.push(
      `preferenza cura intima: ${genderLabel[request.intimate_care_gender_preference].toLowerCase()}`,
    );
  }
  if (recipient.diet && recipient.diet.length > 0) {
    notes.push(`dieta: ${recipient.diet.map((d) => dietLabel[d].toLowerCase()).join(", ")}`);
  }
  if (notes.length > 0) {
    highlights.push(`Indicazioni pratiche: ${notes.join("; ")}.`);
  }
  // In the family's own words. The proposals are judged on these too.
  if (recipient.cooking_habits) {
    highlights.push(`Abitudini in cucina: ${recipient.cooking_habits}`);
  }
  if (recipient.religious_practices_to_respect) {
    highlights.push(
      `Pratiche religiose da rispettare: ${recipient.religious_practices_to_respect}`,
    );
  }

  if (request.requester.prefers_phone_call) {
    highlights.push("Il richiedente preferisce essere contattato telefonicamente.");
  }

  return highlights;
}

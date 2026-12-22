import { addressPayload } from "@/components/address/address";

import type {
  AvailabilityType,
  CareRequestIn,
  Diet,
  FamilyFormDraft,
  FunctionalNeed,
  Gender,
  Relationship,
  StepId,
} from "./types";

const BASE_STEPS: readonly StepId[] = [
  "relationship",
  "recipient_identity",
  "municipality",
  "needs",
  "care_type",
  "schedule",
  "period",
  "private_room",
  "languages",
  "diet_cooking",
  "religious_practices",
  "pets",
  "smoking",
  "driver",
  "intimate_care",
  "free_text",
  "contact",
  "consent",
  "summary",
];

export const VALID_RELATIONSHIPS = new Set<Relationship>([
  "self",
  "child",
  "spouse",
  "relative",
  "friend",
  "social_worker",
  "other",
]);

export const VALID_NEEDS = new Set<FunctionalNeed>([
  "personal_hygiene",
  "dressing",
  "transfers",
  "walking_support",
  "feeding",
  "medication_reminders",
  "night_supervision",
  "cognitive_support",
  "household",
  "cooking",
  "shopping_errands",
  "accompaniment",
  "companionship",
]);

export const VALID_CARE_TYPES = new Set<AvailabilityType>(["live_in", "day", "night", "hourly"]);

export const VALID_DIETS = new Set<Diet>([
  "vegetarian",
  "vegan",
  "no_pork",
  "halal",
  "kosher",
  "gluten_free",
  "diabetic",
  "low_salt",
  "soft_food",
]);

export const VALID_GENDERS = new Set<Gender>(["female", "male", "other"]);

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const PHONE_RE = /^\+?[0-9 ]{6,20}$/;
const ISTAT_RE = /^\d{6}$/;
const LANG_RE = /^[a-z]{2}$/;
const ISO_DATE_RE = /^\d{4}-\d{2}-\d{2}$/;
const TIME_RE = /^([01]\d|2[0-3]):[0-5]\d$/;

export function isValidTime(value: string): boolean {
  return TIME_RE.test(value);
}

export const MAX_NAME_LENGTH = 80;
export const MAX_COOKING_LENGTH = 500;
export const MAX_RELIGIOUS_LENGTH = 500;
export const MAX_FREE_TEXT_LENGTH = 2000;
export const MIN_BIRTH_YEAR = 1900;
export const MAX_BIRTH_YEAR = 2010;

export function containsNul(value: string): boolean {
  return value.includes("\0");
}

export function isValidEmail(raw: string): boolean {
  return !containsNul(raw) && raw.length <= 254 && EMAIL_RE.test(raw);
}

export function normalizePhone(raw: string): string {
  return raw.trim().replace(/\s+/g, " ");
}

export function isValidPhone(raw: string): boolean {
  const normalized = normalizePhone(raw);
  return !containsNul(normalized) && PHONE_RE.test(normalized);
}

/** Current calendar date (YYYY-MM-DD) in Europe/Rome, matching the API's period.start check. */
export function todayInRomeIso(now: Date = new Date()): string {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Europe/Rome",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(now);
  const year = parts.find((p) => p.type === "year")?.value ?? "2026";
  const month = parts.find((p) => p.type === "month")?.value ?? "01";
  const day = parts.find((p) => p.type === "day")?.value ?? "01";
  return `${year}-${month}-${day}`;
}

export function getActiveSteps(draft: Pick<FamilyFormDraft, "careType">): StepId[] {
  return BASE_STEPS.filter((step) => step !== "private_room" || draft.careType === "live_in");
}

export function validatePhoneCallback(firstName: string, phone: string): Record<string, string> {
  const errors: Record<string, string> = {};
  const trimmedName = firstName.trim();
  if (!trimmedName) {
    errors.requesterFirstName = "Inserisci il tuo nome.";
  } else if (containsNul(trimmedName)) {
    errors.requesterFirstName = "Il nome contiene caratteri non validi.";
  } else if (trimmedName.length > MAX_NAME_LENGTH) {
    errors.requesterFirstName = `Il nome può contenere al massimo ${MAX_NAME_LENGTH} caratteri.`;
  }

  const normalizedPhone = normalizePhone(phone);
  if (!normalizedPhone) {
    errors.requesterPhone = "Inserisci il tuo numero di telefono per essere richiamato.";
  } else if (!isValidPhone(normalizedPhone)) {
    errors.requesterPhone =
      "Inserisci un numero di telefono valido (solo cifre, spazi e opzionale +, da 6 a 20 caratteri).";
  }

  return errors;
}

export function validateStep(
  step: StepId,
  draft: FamilyFormDraft,
  todayIso: string = todayInRomeIso(),
): Record<string, string> {
  const errors: Record<string, string> = {};

  switch (step) {
    case "relationship": {
      if (!draft.relationship || !VALID_RELATIONSHIPS.has(draft.relationship)) {
        errors.relationship = "Seleziona per chi stai cercando assistenza.";
      }
      break;
    }

    case "recipient_identity": {
      const name = draft.recipientFirstName.trim();
      if (!name) {
        errors.recipientFirstName = "Inserisci il nome della persona da assistere.";
      } else if (containsNul(name)) {
        errors.recipientFirstName = "Il nome contiene caratteri non validi.";
      } else if (name.length > MAX_NAME_LENGTH) {
        errors.recipientFirstName = `Il nome può contenere al massimo ${MAX_NAME_LENGTH} caratteri.`;
      }

      const rawYear = draft.recipientBirthYear.trim();
      if (!rawYear) {
        errors.recipientBirthYear = "Inserisci l'anno di nascita.";
      } else if (!/^\d{4}$/.test(rawYear)) {
        errors.recipientBirthYear = "Inserisci un anno di 4 cifre (esempio: 1942).";
      } else {
        const year = Number.parseInt(rawYear, 10);
        if (year < MIN_BIRTH_YEAR || year > MAX_BIRTH_YEAR) {
          errors.recipientBirthYear = `L'anno di nascita deve essere compreso tra ${MIN_BIRTH_YEAR} e ${MAX_BIRTH_YEAR}.`;
        }
      }
      break;
    }

    case "municipality": {
      if (!draft.municipality || !ISTAT_RE.test(draft.municipality.istat_code)) {
        errors.municipality = "Scrivi l'indirizzo e sceglilo dall'elenco, oppure scegli il comune.";
      }
      break;
    }

    case "needs": {
      const validNeeds = draft.functionalNeeds.filter((n) => VALID_NEEDS.has(n));
      if (validNeeds.length === 0) {
        errors.functionalNeeds = "Seleziona almeno un bisogno di assistenza.";
      }
      break;
    }

    case "care_type": {
      if (!draft.careType || !VALID_CARE_TYPES.has(draft.careType)) {
        errors.careType = "Seleziona il tipo di presenza.";
      }
      break;
    }

    case "schedule": {
      const uniqueDays = Array.from(new Set(draft.weekdays)).filter(
        (d) => Number.isInteger(d) && d >= 1 && d <= 7,
      );
      if (uniqueDays.length === 0) {
        errors.weekdays = "Seleziona almeno un giorno della settimana.";
      }

      const isLiveIn = draft.careType === "live_in";
      if (!isLiveIn) {
        const start = draft.startTime.trim();
        const end = draft.endTime.trim();
        if (!start) {
          errors.startTime = "Indica l'orario di inizio.";
        } else if (!TIME_RE.test(start)) {
          errors.startTime = "Inserisci un orario di inizio valido (HH:MM).";
        }
        if (!end) {
          errors.endTime = "Indica l'orario di fine.";
        } else if (!TIME_RE.test(end)) {
          errors.endTime = "Inserisci un orario di fine valido (HH:MM).";
        }
        if (TIME_RE.test(start) && TIME_RE.test(end)) {
          if (start === end) {
            errors.endTime = "L'orario di inizio e quello di fine devono essere diversi.";
          } else if (end < start && draft.careType !== "night") {
            errors.endTime =
              "L'orario di fine deve essere dopo quello di inizio. Se serve assistenza fino al mattino dopo, torna indietro e scegli «Di notte».";
          }
        }
      }
      break;
    }

    case "period": {
      const start = draft.periodStart.trim();
      const end = draft.periodEnd.trim();
      if (!start) {
        errors.periodStart = "Indica la data di inizio dell'assistenza.";
      } else if (!ISO_DATE_RE.test(start)) {
        errors.periodStart = "Inserisci una data di inizio valida.";
      } else if (start < todayIso) {
        errors.periodStart = "La data di inizio deve essere oggi o una data futura.";
      }

      if (end) {
        if (!ISO_DATE_RE.test(end)) {
          errors.periodEnd = "Inserisci una data di fine valida.";
        } else if (start && ISO_DATE_RE.test(start) && end < start) {
          errors.periodEnd = "La data di fine non può essere precedente alla data di inizio.";
        }
      }
      break;
    }

    case "private_room": {
      if (draft.careType === "live_in" && draft.privateRoomAvailable === null) {
        errors.privateRoomAvailable = "Indica se è disponibile una stanza privata per la badante.";
      }
      break;
    }

    case "languages": {
      const validLanguages = draft.languages.filter((code) => LANG_RE.test(code));
      if (validLanguages.length === 0) {
        errors.languages = "Seleziona almeno una lingua parlata.";
      }
      break;
    }

    case "diet_cooking": {
      if (containsNul(draft.cookingHabits)) {
        errors.cookingHabits = "Il testo contiene caratteri non validi.";
      } else if (draft.cookingHabits.trim().length > MAX_COOKING_LENGTH) {
        errors.cookingHabits = `Puoi inserire al massimo ${MAX_COOKING_LENGTH} caratteri.`;
      }
      break;
    }

    case "religious_practices": {
      if (containsNul(draft.religiousPracticesToRespect)) {
        errors.religiousPracticesToRespect = "Il testo contiene caratteri non validi.";
      } else if (draft.religiousPracticesToRespect.trim().length > MAX_RELIGIOUS_LENGTH) {
        errors.religiousPracticesToRespect = `Puoi inserire al massimo ${MAX_RELIGIOUS_LENGTH} caratteri.`;
      }
      break;
    }

    case "pets":
    case "smoking":
    case "driver":
    case "intimate_care":
      break;

    case "free_text": {
      if (containsNul(draft.freeText)) {
        errors.freeText = "Il testo contiene caratteri non validi.";
      } else if (draft.freeText.trim().length > MAX_FREE_TEXT_LENGTH) {
        errors.freeText = `Puoi inserire al massimo ${MAX_FREE_TEXT_LENGTH} caratteri.`;
      }
      break;
    }

    case "contact": {
      const firstName = draft.requesterFirstName.trim();
      const lastName = draft.requesterLastName.trim();
      const email = draft.requesterEmail.trim();
      const phone = normalizePhone(draft.requesterPhone);

      if (!firstName) {
        errors.requesterFirstName = "Inserisci il tuo nome.";
      } else if (containsNul(firstName)) {
        errors.requesterFirstName = "Il nome contiene caratteri non validi.";
      } else if (firstName.length > MAX_NAME_LENGTH) {
        errors.requesterFirstName = `Il nome può contenere al massimo ${MAX_NAME_LENGTH} caratteri.`;
      }

      if (!lastName) {
        errors.requesterLastName = "Inserisci il tuo cognome.";
      } else if (containsNul(lastName)) {
        errors.requesterLastName = "Il cognome contiene caratteri non validi.";
      } else if (lastName.length > MAX_NAME_LENGTH) {
        errors.requesterLastName = `Il cognome può contenere al massimo ${MAX_NAME_LENGTH} caratteri.`;
      }

      if (!email) {
        errors.requesterEmail = "Inserisci la tua email per ricevere il link di stato.";
      } else if (!isValidEmail(email)) {
        errors.requesterEmail = "Inserisci un indirizzo email valido.";
      }

      if (draft.prefersPhoneCall && !phone) {
        errors.requesterPhone =
          "Hai indicato di preferire una telefonata: inserisci il tuo numero di telefono.";
      } else if (phone && !isValidPhone(phone)) {
        errors.requesterPhone =
          "Inserisci un numero di telefono valido (solo cifre, spazi e opzionale +, da 6 a 20 caratteri).";
      }
      break;
    }

    case "consent": {
      if (!draft.consentHealthData) {
        errors.consentHealthData =
          "È necessario accettare il consenso al trattamento dei dati sulla salute per inviare la richiesta.";
      }
      break;
    }

    case "summary":
      break;
  }

  return errors;
}

export function findFirstInvalidStep(
  draft: FamilyFormDraft,
  todayIso: string = todayInRomeIso(),
): StepId | null {
  for (const step of getActiveSteps(draft)) {
    if (step === "summary") continue;
    const errors = validateStep(step, draft, todayIso);
    if (Object.keys(errors).length > 0) {
      return step;
    }
  }
  return null;
}

/**
 * Maps an API 422 field key (from `extractFieldErrors`) back to the wizard step
 * where the user can fix it.
 */
export function mapApiFieldToStep(fieldKey: string): StepId | null {
  const key = fieldKey.trim();
  if (key.includes("relationship_to_recipient")) return "relationship";
  if (key === "care_recipient.first_name" || key.includes("birth_year"))
    return "recipient_identity";
  if (key.includes("municipality_code") || key.includes("care_recipient.address"))
    return "municipality";
  if (key.includes("functional_needs")) return "needs";
  if (key.includes("care_type")) return "care_type";
  if (
    key.includes("schedule") ||
    key.includes("weekdays") ||
    key.includes("start_time") ||
    key.includes("end_time")
  ) {
    return "schedule";
  }
  if (key === "period" || key.startsWith("period.") || key === "start" || key === "end") {
    return "period";
  }
  if (key.includes("private_room_available")) return "private_room";
  if (key.includes("languages")) return "languages";
  if (key.includes("diet") || key.includes("cooking_habits")) return "diet_cooking";
  if (key.includes("religious_practices_to_respect")) return "religious_practices";
  if (key.includes("pets_at_home")) return "pets";
  if (key.includes("smoking_ok")) return "smoking";
  if (key.includes("needs_driver")) return "driver";
  if (key.includes("intimate_care_gender_preference")) return "intimate_care";
  if (key.includes("free_text")) return "free_text";
  if (
    key.startsWith("requester.") ||
    key === "email" ||
    key === "phone" ||
    key === "first_name" ||
    key === "last_name"
  ) {
    return "contact";
  }
  if (key.includes("consent_health_data")) return "consent";
  return null;
}

/**
 * Builds a strict `CareRequestIn` payload ready for `POST /family/requests`.
 * Throws an Error (Italian message) if any required field is missing or invalid.
 */
export function buildCareRequestPayload(
  draft: FamilyFormDraft,
  todayIso: string = todayInRomeIso(),
): CareRequestIn {
  const invalidStep = findFirstInvalidStep(draft, todayIso);
  if (invalidStep !== null) {
    throw new Error(`Dati incompleti o non validi nella sezione: ${invalidStep}`);
  }

  const careType = draft.careType as AvailabilityType;
  const isLiveIn = careType === "live_in";
  const sortedWeekdays = Array.from(new Set(draft.weekdays))
    .filter((d) => Number.isInteger(d) && d >= 1 && d <= 7)
    .sort((a, b) => a - b);

  const uniqueNeeds = Array.from(new Set(draft.functionalNeeds)).filter((n) => VALID_NEEDS.has(n));
  const uniqueLanguages = Array.from(new Set(draft.languages)).filter((l) => LANG_RE.test(l));
  const uniqueDiets = Array.from(new Set(draft.diet)).filter((d) => VALID_DIETS.has(d));

  const trimmedCooking = draft.cookingHabits.trim();
  const trimmedReligious = draft.religiousPracticesToRespect.trim();
  const trimmedFreeText = draft.freeText.trim();
  const normalizedPhone = normalizePhone(draft.requesterPhone);
  const trimmedPeriodEnd = draft.periodEnd.trim();

  return {
    requester: {
      first_name: draft.requesterFirstName.trim(),
      last_name: draft.requesterLastName.trim(),
      email: draft.requesterEmail.trim(),
      phone: normalizedPhone ? normalizedPhone : null,
      relationship_to_recipient: draft.relationship as Relationship,
      prefers_phone_call: Boolean(draft.prefersPhoneCall),
    },
    care_recipient: {
      first_name: draft.recipientFirstName.trim(),
      birth_year: Number.parseInt(draft.recipientBirthYear.trim(), 10),
      municipality_code: draft.municipality!.istat_code,
      address: addressPayload(draft.address),
      functional_needs: uniqueNeeds,
      languages: uniqueLanguages,
      diet: uniqueDiets,
      cooking_habits: trimmedCooking ? trimmedCooking : null,
      religious_practices_to_respect: trimmedReligious ? trimmedReligious : null,
      pets_at_home: Boolean(draft.petsAtHome),
      smoking_ok: Boolean(draft.smokingOk),
    },
    care_type: careType,
    schedule: isLiveIn
      ? {
          weekdays: sortedWeekdays,
          start_time: null,
          end_time: null,
        }
      : {
          weekdays: sortedWeekdays,
          start_time: draft.startTime.trim(),
          end_time: draft.endTime.trim(),
        },
    period: {
      start: draft.periodStart.trim(),
      end: trimmedPeriodEnd ? trimmedPeriodEnd : null,
    },
    private_room_available: isLiveIn ? draft.privateRoomAvailable : null,
    needs_driver: Boolean(draft.needsDriver),
    intimate_care_gender_preference:
      draft.intimateCareGenderPreference && VALID_GENDERS.has(draft.intimateCareGenderPreference)
        ? draft.intimateCareGenderPreference
        : null,
    free_text: trimmedFreeText ? trimmedFreeText : null,
    consent_health_data: draft.consentHealthData,
  };
}

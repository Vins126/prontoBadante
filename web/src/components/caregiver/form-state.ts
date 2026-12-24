/**
 * State, client-side validation (mirroring CaregiverApplicationIn + B1 service rules),
 * payload builder, and server-error mapping for the caregiver application wizard (spec B3).
 */
import { addressPayload, type AddressIn } from "@/components/address/address";
import { timesForCareType } from "@/components/form/schedule-times";
import { italian, type Translator } from "@/lib/i18n/context";

import type {
  AvailabilityIn,
  AvailabilityType,
  CaregiverApplicationIn,
  Diet,
  Gender,
  LanguageIn,
  LanguageLevel,
  MunicipalityOut,
  QualificationIn,
  QualificationType,
  Skill,
  SkillIn,
  StepNumber,
} from "./labels";

export interface LanguageDraft {
  id: string;
  language: string;
  level: LanguageLevel | "";
}

export interface SkillDraft {
  selected: boolean;
  years_experience: string;
}

export interface QualificationDraft {
  id: string;
  type: QualificationType | "";
  title: string;
  issuer: string;
  issued_on: string;
  expires_on: string;
}

export interface AvailabilityDraft {
  id: string;
  type: AvailabilityType | "";
  weekdays: number[];
  start_time: string;
  end_time: string;
  start: string;
  end: string;
  min_weeks: string;
  max_weeks: string;
}

export interface CaregiverFormState {
  // Step 1: Dati personali
  first_name: string;
  last_name: string;
  birth_date: string;
  gender: Gender | "";
  email: string;
  phone: string;
  password: string;
  // Step 2: Zona e spostamenti
  municipality_code: string;
  municipality: MunicipalityOut | null;
  /** Null when only the municipality is known. */
  address: AddressIn | null;
  max_distance_km: string;
  has_driving_license: boolean;
  has_car: boolean;
  // Step 3: Lingue
  languages: LanguageDraft[];
  // Step 4: Competenze (keyed by Skill code)
  skills: Partial<Record<Skill, SkillDraft>>;
  // Step 5: Qualifiche
  qualifications: QualificationDraft[];
  // Step 6: Disponibilità
  availabilities: AvailabilityDraft[];
  // Step 7: Abitudini, presentazione, privacy
  ok_with_pets: boolean;
  smoker: boolean;
  cooking_styles: string[];
  diets_handled: Diet[];
  bio: string;
  privacy_accepted: boolean;
}

export type ValidationErrors = Record<string, string>;

export const MAX_NAME_LENGTH = 80;
export const MIN_PASSWORD_LENGTH = 12;
export const MAX_PASSWORD_LENGTH = 128;
export const MAX_DISTANCE_KM = 300;
export const MAX_YEARS_EXPERIENCE = 60;
export const MAX_QUALIFICATION_TEXT_LENGTH = 200;
export const MAX_COOKING_STYLE_LENGTH = 40;
export const MAX_BIO_LENGTH = 2000;
export const MAX_WEEKS = 520; // well within PostgreSQL SmallInteger (32767)

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const PHONE_RE = /^\+?[0-9 ]{6,20}$/;
const ISTAT_RE = /^\d{6}$/;
const LANGUAGE_CODE_RE = /^[a-z]{2}$/;
const ISO_DATE_RE = /^(\d{4})-(\d{2})-(\d{2})$/;
const TIME_HM_RE = /^([01]\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?$/;

let draftCounter = 0;
export function nextDraftId(prefix: string): string {
  draftCounter += 1;
  return `${prefix}-${draftCounter}`;
}

export function createEmptyLanguage(id = nextDraftId("lang")): LanguageDraft {
  return { id, language: "", level: "" };
}

export function createEmptyQualification(id = nextDraftId("qual")): QualificationDraft {
  return {
    id,
    type: "",
    title: "",
    issuer: "",
    issued_on: "",
    expires_on: "",
  };
}

export function createEmptyAvailability(id = nextDraftId("avail")): AvailabilityDraft {
  return {
    id,
    type: "",
    weekdays: [],
    start_time: "",
    end_time: "",
    start: getRomeTodayIso(),
    end: "",
    min_weeks: "",
    max_weeks: "",
  };
}

/** Fills what is empty, so that what is on screen is already an answer. */
export function withSuggestedAvailability(item: AvailabilityDraft): AvailabilityDraft {
  const { startTime, endTime } =
    item.type === "live_in"
      ? { startTime: "", endTime: "" }
      : timesForCareType(item.type, item.start_time, item.end_time);
  return {
    ...item,
    start_time: startTime,
    end_time: endTime,
    start: item.start || getRomeTodayIso(),
  };
}

export function createInitialFormState(): CaregiverFormState {
  return {
    first_name: "",
    last_name: "",
    birth_date: "",
    gender: "",
    email: "",
    phone: "",
    password: "",
    municipality_code: "",
    municipality: null,
    address: null,
    max_distance_km: "20",
    has_driving_license: false,
    has_car: false,
    languages: [createEmptyLanguage("lang-initial")],
    skills: {},
    qualifications: [],
    availabilities: [createEmptyAvailability("avail-initial")],
    ok_with_pets: true,
    smoker: false,
    cooking_styles: [],
    diets_handled: [],
    bio: "",
    privacy_accepted: false,
  };
}

export function hasNul(value: string): boolean {
  return value.includes("\0");
}

/** Returns today's calendar date (YYYY-MM-DD) in Europe/Rome, matching B1 server validation. */
export function getRomeTodayIso(now: Date = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Europe/Rome",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(now);
}

interface CalendarDate {
  year: number;
  month: number;
  day: number;
}

export function parseIsoDate(value: string): CalendarDate | null {
  const match = ISO_DATE_RE.exec(value.trim());
  if (!match) return null;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  if (month < 1 || month > 12 || day < 1 || day > 31) return null;
  const check = new Date(Date.UTC(year, month - 1, day));
  if (
    check.getUTCFullYear() !== year ||
    check.getUTCMonth() !== month - 1 ||
    check.getUTCDate() !== day
  ) {
    return null;
  }
  return { year, month, day };
}

export function ageOnDate(birth: CalendarDate, on: CalendarDate): number {
  let years = on.year - birth.year;
  if (on.month < birth.month || (on.month === birth.month && on.day < birth.day)) {
    years -= 1;
  }
  return years;
}

function parseStrictInt(raw: string): number | null {
  const trimmed = raw.trim();
  if (!/^-?\d+$/.test(trimmed)) return null;
  const parsed = Number(trimmed);
  return Number.isSafeInteger(parsed) ? parsed : null;
}

function normalizeTime(raw: string): string | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  const match = TIME_HM_RE.exec(trimmed);
  if (!match) return null;
  return `${match[1]}:${match[2]}`;
}

export function validateStep(
  step: StepNumber,
  state: CaregiverFormState,
  now: Date = new Date(),
): ValidationErrors {
  const errors: ValidationErrors = {};

  if (step === 1) {
    const firstName = state.first_name.trim();
    if (hasNul(state.first_name)) {
      errors.first_name = "Contiene caratteri non validi.";
    } else if (!firstName) {
      errors.first_name = "Inserisci il tuo nome.";
    } else if (state.first_name.length > MAX_NAME_LENGTH) {
      errors.first_name = `Il nome può contenere al massimo ${MAX_NAME_LENGTH} caratteri.`;
    }

    const lastName = state.last_name.trim();
    if (hasNul(state.last_name)) {
      errors.last_name = "Contiene caratteri non validi.";
    } else if (!lastName) {
      errors.last_name = "Inserisci il tuo cognome.";
    } else if (state.last_name.length > MAX_NAME_LENGTH) {
      errors.last_name = `Il cognome può contenere al massimo ${MAX_NAME_LENGTH} caratteri.`;
    }

    if (!state.birth_date.trim()) {
      errors.birth_date = "Inserisci la tua data di nascita.";
    } else {
      const birth = parseIsoDate(state.birth_date);
      const today = parseIsoDate(getRomeTodayIso(now));
      if (!birth || !today) {
        errors.birth_date = "Inserisci una data di nascita valida.";
      } else if (ageOnDate(birth, today) < 18) {
        errors.birth_date = "Per candidarti devi avere almeno 18 anni.";
      } else if (ageOnDate(birth, today) > 120) {
        errors.birth_date = "Controlla l'anno di nascita inserito.";
      }
    }

    if (state.gender !== "female" && state.gender !== "male" && state.gender !== "other") {
      errors.gender = "Seleziona un'opzione per il genere.";
    }

    const email = state.email.trim();
    if (hasNul(state.email)) {
      errors.email = "Contiene caratteri non validi.";
    } else if (!email || !EMAIL_RE.test(email) || email.length > 254) {
      errors.email = "Inserisci un indirizzo email valido.";
    }

    const phone = state.phone.trim();
    if (hasNul(state.phone)) {
      errors.phone = "Contiene caratteri non validi.";
    } else if (!phone) {
      errors.phone = "Inserisci il tuo numero di telefono.";
    } else if (!PHONE_RE.test(phone)) {
      errors.phone =
        "Inserisci un numero di telefono valido (da 6 a 20 cifre o spazi, eventuale + iniziale).";
    }

    if (hasNul(state.password)) {
      errors.password = "Contiene caratteri non validi.";
    } else if (!state.password) {
      errors.password = "Scegli una password per il tuo account.";
    } else if (state.password.length < MIN_PASSWORD_LENGTH) {
      errors.password = `La password deve contenere almeno ${MIN_PASSWORD_LENGTH} caratteri.`;
    } else if (state.password.length > MAX_PASSWORD_LENGTH) {
      errors.password = `La password può contenere al massimo ${MAX_PASSWORD_LENGTH} caratteri.`;
    } else if (!state.password.trim()) {
      errors.password = "La password non può essere fatta solo di spazi.";
    }

    return errors;
  }

  if (step === 2) {
    if (!state.municipality_code || !ISTAT_RE.test(state.municipality_code)) {
      errors.municipality_code =
        "Scrivi l'indirizzo e sceglilo dall'elenco, oppure scegli il comune.";
    }

    const distance = parseStrictInt(state.max_distance_km);
    if (distance === null) {
      errors.max_distance_km = "Inserisci un numero intero di chilometri.";
    } else if (distance < 0 || distance > MAX_DISTANCE_KM) {
      errors.max_distance_km = `Inserisci una distanza compresa tra 0 e ${MAX_DISTANCE_KM} km.`;
    }

    return errors;
  }

  if (step === 3) {
    if (state.languages.length === 0) {
      errors.languages = "Indica almeno una lingua parlata.";
      return errors;
    }

    const seen = new Set<string>();
    state.languages.forEach((item, index) => {
      const code = item.language.trim().toLowerCase();
      if (!code || !LANGUAGE_CODE_RE.test(code)) {
        errors[`languages.${index}.language`] = "Seleziona una lingua.";
      } else if (seen.has(code)) {
        errors[`languages.${index}.language`] = "Non inserire la stessa lingua più volte.";
      } else {
        seen.add(code);
      }

      if (
        item.level !== "basic" &&
        item.level !== "intermediate" &&
        item.level !== "fluent" &&
        item.level !== "native"
      ) {
        errors[`languages.${index}.level`] = "Seleziona il livello linguistico.";
      }
    });

    return errors;
  }

  if (step === 4) {
    (Object.entries(state.skills) as Array<[Skill, SkillDraft | undefined]>).forEach(
      ([skillCode, draft]) => {
        if (!draft || !draft.selected) return;
        const years = parseStrictInt(draft.years_experience);
        if (years === null) {
          errors[`skills.${skillCode}.years_experience`] =
            "Inserisci un numero intero di anni di esperienza.";
        } else if (years < 0 || years > MAX_YEARS_EXPERIENCE) {
          errors[`skills.${skillCode}.years_experience`] =
            `Gli anni di esperienza devono essere compresi tra 0 e ${MAX_YEARS_EXPERIENCE}.`;
        }
      },
    );
    return errors;
  }

  if (step === 5) {
    state.qualifications.forEach((item, index) => {
      if (!item.type) {
        errors[`qualifications.${index}.type`] = "Seleziona il tipo di qualifica.";
      }

      if (hasNul(item.title)) {
        errors[`qualifications.${index}.title`] = "Contiene caratteri non validi.";
      } else if (item.title.trim().length > MAX_QUALIFICATION_TEXT_LENGTH) {
        errors[`qualifications.${index}.title`] =
          `Il titolo può contenere al massimo ${MAX_QUALIFICATION_TEXT_LENGTH} caratteri.`;
      }

      const issuer = item.issuer.trim();
      if (hasNul(item.issuer)) {
        errors[`qualifications.${index}.issuer`] = "Contiene caratteri non validi.";
      } else if (!issuer) {
        errors[`qualifications.${index}.issuer`] =
          "Inserisci l'ente che ha rilasciato la qualifica.";
      } else if (issuer.length > MAX_QUALIFICATION_TEXT_LENGTH) {
        errors[`qualifications.${index}.issuer`] =
          `L'ente può contenere al massimo ${MAX_QUALIFICATION_TEXT_LENGTH} caratteri.`;
      }

      const issued = item.issued_on.trim() ? parseIsoDate(item.issued_on) : null;
      if (!item.issued_on.trim()) {
        errors[`qualifications.${index}.issued_on`] = "Inserisci la data di rilascio.";
      } else if (!issued) {
        errors[`qualifications.${index}.issued_on`] = "Inserisci una data di rilascio valida.";
      }

      if (item.expires_on.trim()) {
        const expires = parseIsoDate(item.expires_on);
        if (!expires) {
          errors[`qualifications.${index}.expires_on`] = "Inserisci una data di scadenza valida.";
        } else if (issued && item.expires_on.trim() < item.issued_on.trim()) {
          errors[`qualifications.${index}.expires_on`] =
            "La data di scadenza non può precedere la data di rilascio.";
        }
      }
    });
    return errors;
  }

  if (step === 6) {
    if (state.availabilities.length === 0) {
      errors.availabilities = "Indica almeno una disponibilità.";
      return errors;
    }

    state.availabilities.forEach((item, index) => {
      if (
        item.type !== "live_in" &&
        item.type !== "day" &&
        item.type !== "night" &&
        item.type !== "hourly"
      ) {
        errors[`availabilities.${index}.type`] = "Seleziona il tipo di disponibilità.";
      }

      const validDays = Array.from(new Set(item.weekdays)).filter((d) => d >= 1 && d <= 7);
      if (validDays.length === 0) {
        errors[`availabilities.${index}.schedule.weekdays`] =
          "Seleziona almeno un giorno della settimana.";
      }

      const startTime = item.start_time.trim() ? normalizeTime(item.start_time) : null;
      const endTime = item.end_time.trim() ? normalizeTime(item.end_time) : null;

      if (item.type === "live_in") {
        if (item.start_time.trim() && !startTime) {
          errors[`availabilities.${index}.schedule.start_time`] = "Inserisci un orario valido.";
        }
      } else if (item.type) {
        if (!item.start_time.trim()) {
          errors[`availabilities.${index}.schedule.start_time`] =
            "Indica l'orario di inizio per questo tipo di assistenza.";
        } else if (!startTime) {
          errors[`availabilities.${index}.schedule.start_time`] =
            "Inserisci un orario di inizio valido.";
        }

        if (!item.end_time.trim()) {
          errors[`availabilities.${index}.schedule.end_time`] =
            "Indica l'orario di fine per questo tipo di assistenza.";
        } else if (!endTime) {
          errors[`availabilities.${index}.schedule.end_time`] =
            "Inserisci un orario di fine valido.";
        } else if (startTime && startTime === endTime) {
          errors[`availabilities.${index}.schedule.end_time`] =
            "L'orario di inizio e quello di fine devono essere diversi.";
        }
      }

      const periodStart = item.start.trim() ? parseIsoDate(item.start) : null;
      if (!item.start.trim()) {
        errors[`availabilities.${index}.period.start`] = "Indica da quando sei disponibile.";
      } else if (!periodStart) {
        errors[`availabilities.${index}.period.start`] = "Inserisci una data di inizio valida.";
      }

      if (item.end.trim()) {
        const periodEnd = parseIsoDate(item.end);
        if (!periodEnd) {
          errors[`availabilities.${index}.period.end`] = "Inserisci una data di fine valida.";
        } else if (periodStart && item.end.trim() < item.start.trim()) {
          errors[`availabilities.${index}.period.end`] =
            "La data di fine non può essere precedente alla data di inizio.";
        }
      }

      let minWeeks: number | null = null;
      if (item.min_weeks.trim()) {
        minWeeks = parseStrictInt(item.min_weeks);
        if (minWeeks === null || minWeeks < 1 || minWeeks > MAX_WEEKS) {
          errors[`availabilities.${index}.min_weeks`] =
            `Inserisci un numero intero di settimane compreso tra 1 e ${MAX_WEEKS}.`;
          minWeeks = null;
        }
      }

      let maxWeeks: number | null = null;
      if (item.max_weeks.trim()) {
        maxWeeks = parseStrictInt(item.max_weeks);
        if (maxWeeks === null || maxWeeks < 1 || maxWeeks > MAX_WEEKS) {
          errors[`availabilities.${index}.max_weeks`] =
            `Inserisci un numero intero di settimane compreso tra 1 e ${MAX_WEEKS}.`;
          maxWeeks = null;
        }
      }

      if (minWeeks !== null && maxWeeks !== null && maxWeeks < minWeeks) {
        errors[`availabilities.${index}.max_weeks`] =
          "La durata massima non può essere inferiore alla durata minima.";
      }
    });

    return errors;
  }

  if (step === 7) {
    for (const style of state.cooking_styles) {
      if (hasNul(style)) {
        errors.cooking_styles = "Gli stili di cucina contengono caratteri non validi.";
        break;
      }
      if (style.trim().length > MAX_COOKING_STYLE_LENGTH) {
        errors.cooking_styles = `Ogni stile di cucina può contenere al massimo ${MAX_COOKING_STYLE_LENGTH} caratteri.`;
        break;
      }
    }

    if (hasNul(state.bio)) {
      errors.bio = "Contiene caratteri non validi.";
    } else if (state.bio.length > MAX_BIO_LENGTH) {
      errors.bio = `La presentazione può contenere al massimo ${MAX_BIO_LENGTH} caratteri.`;
    }

    if (!state.privacy_accepted) {
      errors.privacy_accepted =
        "È necessario accettare l'informativa sulla privacy per inviare la candidatura.";
    }

    return errors;
  }

  return errors;
}

export function validateAllSteps(
  state: CaregiverFormState,
  now: Date = new Date(),
): ValidationErrors {
  const all: ValidationErrors = {};
  const steps: StepNumber[] = [1, 2, 3, 4, 5, 6, 7];
  for (const step of steps) {
    Object.assign(all, validateStep(step, state, now));
  }
  return all;
}

/**
 * Builds a strictly typed `CaregiverApplicationIn` payload from a validated form state.
 * Call only after `validateAllSteps(state)` returns no errors.
 */
export function buildCaregiverApplicationPayload(
  state: CaregiverFormState,
): CaregiverApplicationIn {
  const languages: LanguageIn[] = state.languages.map((item) => ({
    language: item.language.trim().toLowerCase(),
    level: item.level as LanguageLevel,
  }));

  const skills: SkillIn[] = (Object.entries(state.skills) as Array<[Skill, SkillDraft | undefined]>)
    .filter(([, draft]) => Boolean(draft?.selected))
    .map(([skill, draft]) => ({
      skill,
      years_experience: Number(draft!.years_experience.trim()),
    }));

  const qualifications: QualificationIn[] = state.qualifications.map((item) => {
    const trimmedTitle = item.title.trim();
    const trimmedExpires = item.expires_on.trim();
    return {
      type: item.type as QualificationType,
      title: trimmedTitle ? trimmedTitle : null,
      issuer: item.issuer.trim(),
      issued_on: item.issued_on.trim(),
      expires_on: trimmedExpires ? trimmedExpires : null,
    };
  });

  const availabilities: AvailabilityIn[] = state.availabilities.map((item) => {
    const type = item.type as AvailabilityType;
    const weekdays = Array.from(new Set(item.weekdays))
      .filter((d) => d >= 1 && d <= 7)
      .sort((a, b) => a - b);
    const startTime = item.start_time.trim() ? normalizeTime(item.start_time) : null;
    const endTime =
      type === "live_in" ? null : item.end_time.trim() ? normalizeTime(item.end_time) : null;
    const periodEnd = item.end.trim() || null;
    const minWeeks = item.min_weeks.trim() ? Number(item.min_weeks.trim()) : null;
    const maxWeeks = item.max_weeks.trim() ? Number(item.max_weeks.trim()) : null;

    return {
      type,
      schedule: {
        weekdays,
        start_time: startTime,
        end_time: endTime,
      },
      period: {
        start: item.start.trim(),
        end: periodEnd,
      },
      min_weeks: minWeeks,
      max_weeks: maxWeeks,
    };
  });

  const cookingStyles = state.cooking_styles
    .map((style) => style.trim())
    .filter((style) => style.length > 0);
  const trimmedBio = state.bio.trim();

  return {
    first_name: state.first_name.trim(),
    last_name: state.last_name.trim(),
    birth_date: state.birth_date.trim(),
    gender: state.gender as Gender,
    email: state.email.trim(),
    phone: state.phone.trim(),
    password: state.password,
    municipality_code: state.municipality_code.trim(),
    address: addressPayload(state.address),
    max_distance_km: Number(state.max_distance_km.trim()),
    has_driving_license: state.has_driving_license,
    has_car: state.has_car,
    ok_with_pets: state.ok_with_pets,
    smoker: state.smoker,
    cooking_styles: cookingStyles,
    diets_handled: [...state.diets_handled],
    bio: trimmedBio ? trimmedBio : null,
    languages,
    skills,
    qualifications,
    availabilities,
    privacy_accepted: state.privacy_accepted,
  };
}

/**
 * Normalizes server 422/409 field error keys (including short B1 service-level keys and
 * indexed skill paths) so they match our form field keys.
 */
export function normalizeServerFieldErrors(
  rawErrors: Record<string, string>,
  state: CaregiverFormState,
): ValidationErrors {
  const selectedSkills = (Object.entries(state.skills) as Array<[Skill, SkillDraft | undefined]>)
    .filter(([, draft]) => Boolean(draft?.selected))
    .map(([skill]) => skill);

  const normalized: ValidationErrors = {};
  for (const [key, message] of Object.entries(rawErrors)) {
    if (key === "start_time") {
      normalized["availabilities.0.schedule.start_time"] = message;
      continue;
    }
    if (key === "end_time") {
      normalized["availabilities.0.schedule.end_time"] = message;
      continue;
    }
    if (key === "end") {
      normalized["availabilities.0.period.end"] = message;
      continue;
    }
    if (key === "max_weeks") {
      normalized["availabilities.0.max_weeks"] = message;
      continue;
    }
    if (key.startsWith("cooking_styles.")) {
      normalized.cooking_styles = message;
      continue;
    }
    const skillMatch = /^skills\.(\d+)\.years_experience$/.exec(key);
    if (skillMatch) {
      const skillCode = selectedSkills[Number(skillMatch[1])];
      if (skillCode) {
        normalized[`skills.${skillCode}.years_experience`] = message;
        continue;
      }
    }
    normalized[key] = message;
  }
  return normalized;
}

/** Maps a client or server error key to the wizard step (1..7) where that field lives. */
export function stepForErrorKey(key: string): StepNumber {
  if (
    key === "first_name" ||
    key === "last_name" ||
    key === "birth_date" ||
    key === "gender" ||
    key === "email" ||
    key === "phone" ||
    key === "password"
  ) {
    return 1;
  }
  if (
    key === "municipality_code" ||
    key === "address" ||
    key.startsWith("address.") ||
    key === "max_distance_km" ||
    key === "has_driving_license" ||
    key === "has_car"
  ) {
    return 2;
  }
  if (key === "languages" || key.startsWith("languages.")) {
    return 3;
  }
  if (key === "skills" || key.startsWith("skills.")) {
    return 4;
  }
  if (key === "qualifications" || key.startsWith("qualifications.")) {
    return 5;
  }
  if (
    key === "availabilities" ||
    key.startsWith("availabilities.") ||
    key === "start_time" ||
    key === "end_time" ||
    key === "end" ||
    key === "max_weeks"
  ) {
    return 6;
  }
  if (
    key === "ok_with_pets" ||
    key === "smoker" ||
    key === "cooking_styles" ||
    key.startsWith("cooking_styles.") ||
    key === "diets_handled" ||
    key.startsWith("diets_handled.") ||
    key === "bio" ||
    key === "privacy_accepted"
  ) {
    return 7;
  }
  return 8;
}

/** Returns the DOM element id to focus when a user clicks an error item in the summary. */
export function fieldIdForErrorKey(key: string): string {
  if (key === "gender") return "gender-female";
  if (key === "languages") return "lang-0-language";
  if (key === "availabilities") return "avail-0-type-live_in";
  if (key === "cooking_styles") return "cooking-style-input";
  if (key === "municipality_code" || key.startsWith("address")) return "municipality-input";

  const langMatch = /^languages\.(\d+)\.(language|level)$/.exec(key);
  if (langMatch) return `lang-${langMatch[1]}-${langMatch[2]}`;

  const skillMatch = /^skills\.([a-z_]+)\.years_experience$/.exec(key);
  if (skillMatch) return `skill-${skillMatch[1]}-years`;

  const qualMatch = /^qualifications\.(\d+)\.(type|title|issuer|issued_on|expires_on)$/.exec(key);
  if (qualMatch) return `qual-${qualMatch[1]}-${qualMatch[2]}`;

  const availTypeMatch = /^availabilities\.(\d+)\.type$/.exec(key);
  if (availTypeMatch) return `avail-${availTypeMatch[1]}-type-live_in`;

  const availDaysMatch = /^availabilities\.(\d+)\.schedule\.weekdays$/.exec(key);
  if (availDaysMatch) return `avail-${availDaysMatch[1]}-day-1`;

  const availTimeMatch = /^availabilities\.(\d+)\.schedule\.(start_time|end_time)$/.exec(key);
  if (availTimeMatch) return `avail-${availTimeMatch[1]}-${availTimeMatch[2]}`;

  const availPeriodMatch = /^availabilities\.(\d+)\.period\.(start|end)$/.exec(key);
  if (availPeriodMatch) return `avail-${availPeriodMatch[1]}-${availPeriodMatch[2]}`;

  const availWeeksMatch = /^availabilities\.(\d+)\.(min_weeks|max_weeks)$/.exec(key);
  if (availWeeksMatch) return `avail-${availWeeksMatch[1]}-${availWeeksMatch[2]}`;

  return key.replaceAll(".", "-");
}

const SIMPLE_LABELS: Readonly<Record<string, string>> = {
  first_name: "Nome",
  last_name: "Cognome",
  birth_date: "Data di nascita",
  gender: "Genere",
  email: "Email",
  phone: "Telefono",
  password: "Password",
  municipality_code: "Comune",
  max_distance_km: "Raggio di spostamento (km)",
  languages: "Lingue",
  skills: "Competenze",
  qualifications: "Qualifiche",
  availabilities: "Disponibilità",
  cooking_styles: "Stili di cucina",
  diets_handled: "Diete gestite",
  bio: "Presentazione",
  privacy_accepted: "Informativa sulla privacy",
};

export function errorLabelForKey(
  key: string,
  { t, label }: Pick<Translator, "t" | "label"> = italian,
): string {
  if (SIMPLE_LABELS[key]) return label(SIMPLE_LABELS[key]);

  const langMatch = /^languages\.(\d+)\.(language|level)$/.exec(key);
  if (langMatch) {
    const idx = Number(langMatch[1]) + 1;
    return langMatch[2] === "language"
      ? t("Lingua {n}", { n: idx })
      : t("Livello lingua {n}", { n: idx });
  }

  if (/^skills\./.test(key)) {
    return t("Anni di esperienza");
  }

  const qualMatch = /^qualifications\.(\d+)\.(type|title|issuer|issued_on|expires_on)$/.exec(key);
  if (qualMatch) {
    const idx = Number(qualMatch[1]) + 1;
    const fieldName: Record<string, string> = {
      type: "Tipo",
      title: "Titolo",
      issuer: "Ente di rilascio",
      issued_on: "Data di rilascio",
      expires_on: "Data di scadenza",
    };
    return `${t("Qualifica {n}", { n: idx })} — ${label(fieldName[qualMatch[2]])}`;
  }

  const availMatch = /^availabilities\.(\d+)\.(.+)$/.exec(key);
  if (availMatch) {
    const idx = Number(availMatch[1]) + 1;
    const fieldName: Record<string, string> = {
      type: "Tipo di assistenza",
      "schedule.weekdays": "Giorni della settimana",
      "schedule.start_time": "Orario di inizio",
      "schedule.end_time": "Orario di fine",
      "period.start": "Data di inizio",
      "period.end": "Data di fine",
      min_weeks: "Durata minima (settimane)",
      max_weeks: "Durata massima (settimane)",
    };
    return `${t("Disponibilità {n}", { n: idx })} — ${label(fieldName[availMatch[2]] ?? "Campo")}`;
  }

  return t("Campo del modulo");
}

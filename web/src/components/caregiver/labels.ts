/** Italian labels, options, and formatters for the caregiver application form (spec B3). */
import type { components } from "@/lib/api/schema";
import { italian, type Locale, type Translate, type Translator } from "@/lib/i18n/context";

export type CaregiverApplicationIn = components["schemas"]["CaregiverApplicationIn"];
export type CaregiverSummary = components["schemas"]["CaregiverSummary"];
export type Gender = components["schemas"]["Gender"];
export type LanguageLevel = components["schemas"]["LanguageLevel"];
export type QualificationType = components["schemas"]["QualificationType"];
export type AvailabilityType = components["schemas"]["AvailabilityType"];
export type Diet = components["schemas"]["Diet"];
export type Skill = components["schemas"]["Skill"];
export type SkillOut = components["schemas"]["SkillOut"];
export type MunicipalityOut = components["schemas"]["MunicipalityOut"];
export type LanguageIn = components["schemas"]["LanguageIn"];
export type SkillIn = components["schemas"]["SkillIn"];
export type QualificationIn = components["schemas"]["QualificationIn"];
export type AvailabilityIn = components["schemas"]["AvailabilityIn"];

export type StepNumber = 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8;

export interface StepDefinition {
  number: StepNumber;
  shortTitle: string;
  title: string;
  description: string;
}

export const APPLICATION_STEPS: readonly StepDefinition[] = [
  {
    number: 1,
    shortTitle: "Dati personali",
    title: "Dati personali",
    description: "Con email e password entrerai nel tuo profilo.",
  },
  {
    number: 2,
    shortTitle: "Zona e spostamenti",
    title: "Dove vivi e quanto ti sposti",
    description: "Indica dove abiti e fino a che distanza puoi lavorare.",
  },
  {
    number: 3,
    shortTitle: "Lingue",
    title: "Lingue parlate",
    description: "Indica almeno una lingua che parli e il tuo livello di conoscenza.",
  },
  {
    number: 4,
    shortTitle: "Competenze",
    title: "Competenze ed esperienza",
    description: "Tocca quello che sai fare (facoltativo).",
  },
  {
    number: 5,
    shortTitle: "Qualifiche",
    title: "Qualifiche e attestati",
    description: "Aggiungi eventuali attestati o iscrizioni a registri (facoltativo).",
  },
  {
    number: 6,
    shortTitle: "Disponibilità",
    title: "Quando puoi lavorare?",
    description: "Orari e data sono già inseriti: cambiali solo se serve.",
  },
  {
    number: 7,
    shortTitle: "Abitudini e privacy",
    title: "Abitudini, presentazione e privacy",
    description: "Raccontaci come cucini, le tue abitudini e una breve presentazione.",
  },
  {
    number: 8,
    shortTitle: "Riepilogo",
    title: "Riepilogo e invio",
    description: "Controlla i dati inseriti prima di inviare la tua candidatura.",
  },
];

export const GENDER_OPTIONS: ReadonlyArray<{ value: Gender; label: string }> = [
  { value: "female", label: "Donna" },
  { value: "male", label: "Uomo" },
  { value: "other", label: "Altro" },
];

export const GENDER_LABELS: Readonly<Record<Gender, string>> = {
  female: "Donna",
  male: "Uomo",
  other: "Altro",
};

export const LANGUAGE_OPTIONS: ReadonlyArray<{ code: string; label: string }> = [
  { code: "it", label: "Italiano" },
  { code: "sq", label: "Albanese" },
  { code: "ar", label: "Arabo" },
  { code: "bn", label: "Bengalese" },
  { code: "bg", label: "Bulgaro" },
  { code: "zh", label: "Cinese" },
  { code: "hr", label: "Croato" },
  { code: "tl", label: "Filippino (Tagalog)" },
  { code: "fr", label: "Francese" },
  { code: "ka", label: "Georgiano" },
  { code: "el", label: "Greco" },
  { code: "hi", label: "Hindi" },
  { code: "en", label: "Inglese" },
  { code: "pl", label: "Polacco" },
  { code: "pt", label: "Portoghese" },
  { code: "ro", label: "Romeno" },
  { code: "ru", label: "Russo" },
  { code: "sr", label: "Serbo" },
  { code: "es", label: "Spagnolo" },
  { code: "de", label: "Tedesco" },
  { code: "uk", label: "Ucraino" },
  { code: "hu", label: "Ungherese" },
  { code: "ur", label: "Urdu" },
];

const LANGUAGE_LABEL_MAP: ReadonlyMap<string, string> = new Map(
  LANGUAGE_OPTIONS.map((item) => [item.code, item.label]),
);

export function languageLabel(code: string, locale: Locale = "it"): string {
  const normalized = code.trim().toLowerCase();
  const known = locale === "it" && LANGUAGE_LABEL_MAP.get(normalized);
  if (known) return known;
  try {
    const names = new Intl.DisplayNames([locale], { type: "language" });
    const display = names.of(normalized);
    if (display) {
      return display.charAt(0).toUpperCase() + display.slice(1);
    }
  } catch {
    // Fall back to uppercase code below.
  }
  return normalized.toUpperCase();
}

/** Italian first, the others in the alphabet of the reader. */
export function languageOptions(locale: Locale): ReadonlyArray<{ code: string; label: string }> {
  if (locale === "it") return LANGUAGE_OPTIONS;
  const [first, ...others] = LANGUAGE_OPTIONS.map(({ code }) => ({
    code,
    label: languageLabel(code, locale),
  }));
  return [first, ...others.sort((a, b) => a.label.localeCompare(b.label, locale))];
}

export const LANGUAGE_LEVEL_OPTIONS: ReadonlyArray<{ value: LanguageLevel; label: string }> = [
  { value: "basic", label: "Base" },
  { value: "intermediate", label: "Intermedio" },
  { value: "fluent", label: "Fluente" },
  { value: "native", label: "Madrelingua" },
];

export const LANGUAGE_LEVEL_LABELS: Readonly<Record<LanguageLevel, string>> = {
  basic: "Base",
  intermediate: "Intermedio",
  fluent: "Fluente",
  native: "Madrelingua",
};

export const QUALIFICATION_TYPE_OPTIONS: ReadonlyArray<{
  value: QualificationType;
  label: string;
}> = [
  { value: "regional_family_assistant", label: "Attestato regionale assistente familiare" },
  { value: "oss", label: "OSS (Operatore Socio-Sanitario)" },
  { value: "regional_register", label: "Iscrizione registro regionale" },
  { value: "municipal_register", label: "Iscrizione registro comunale" },
  { value: "uni_11766", label: "Certificazione UNI 11766" },
  { value: "first_aid", label: "Primo soccorso" },
  { value: "other", label: "Altro attestato o corso" },
];

export const QUALIFICATION_TYPE_LABELS: Readonly<Record<QualificationType, string>> = {
  regional_family_assistant: "Attestato regionale assistente familiare",
  oss: "OSS (Operatore Socio-Sanitario)",
  regional_register: "Iscrizione registro regionale",
  municipal_register: "Iscrizione registro comunale",
  uni_11766: "Certificazione UNI 11766",
  first_aid: "Primo soccorso",
  other: "Altro attestato o corso",
};

export const AVAILABILITY_TYPE_OPTIONS: ReadonlyArray<{ value: AvailabilityType; label: string }> =
  [
    { value: "day", label: "Di giorno" },
    { value: "night", label: "Di notte" },
    { value: "hourly", label: "A ore" },
    { value: "live_in", label: "Convivenza" },
  ];

export const AVAILABILITY_TYPE_LABELS: Readonly<Record<AvailabilityType, string>> = {
  live_in: "Convivenza",
  day: "Di giorno",
  night: "Di notte",
  hourly: "A ore",
};

export const WEEKDAY_OPTIONS: ReadonlyArray<{ value: number; short: string; full: string }> = [
  { value: 1, short: "Lun", full: "Lunedì" },
  { value: 2, short: "Mar", full: "Martedì" },
  { value: 3, short: "Mer", full: "Mercoledì" },
  { value: 4, short: "Gio", full: "Giovedì" },
  { value: 5, short: "Ven", full: "Venerdì" },
  { value: 6, short: "Sab", full: "Sabato" },
  { value: 7, short: "Dom", full: "Domenica" },
];

const WEEKDAY_SHORT: Readonly<Record<number, string>> = {
  1: "Lun",
  2: "Mar",
  3: "Mer",
  4: "Gio",
  5: "Ven",
  6: "Sab",
  7: "Dom",
};

export const DIET_OPTIONS: ReadonlyArray<{ value: Diet; label: string }> = [
  { value: "vegetarian", label: "Vegetariana" },
  { value: "vegan", label: "Vegana" },
  { value: "no_pork", label: "Senza carne di maiale" },
  { value: "halal", label: "Halal" },
  { value: "kosher", label: "Kosher" },
  { value: "gluten_free", label: "Senza glutine" },
  { value: "diabetic", label: "Per diabete" },
  { value: "low_salt", label: "Povera di sale" },
  { value: "soft_food", label: "Cibi morbidi o frullati" },
];

export const DIET_LABELS: Readonly<Record<Diet, string>> = {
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

export const SUGGESTED_COOKING_STYLES: readonly string[] = [
  "italiana tradizionale",
  "mediterranea",
  "emiliana",
  "vegetariana",
  "dell'Est Europa",
];

export function formatWeekdays(
  weekdays: readonly number[],
  { t, label }: Pick<Translator, "t" | "label"> = italian,
): string {
  const uniqueSorted = Array.from(new Set(weekdays))
    .filter((d) => d >= 1 && d <= 7)
    .sort((a, b) => a - b);

  if (uniqueSorted.length === 0) return t("Nessun giorno selezionato");
  if (uniqueSorted.length === 7) return t("Tutti i giorni (Lun–Dom)");
  return uniqueSorted.map((d) => label(WEEKDAY_SHORT[d])).join(", ");
}

export function formatDateIt(isoDate: string, locale: Locale = "it"): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(isoDate.trim());
  if (!match) return isoDate;
  const utc = new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3])));
  return new Intl.DateTimeFormat(locale, {
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  })
    .format(utc)
    .replace(/ р\.$/, ""); // Ukrainian ends with "year", which would clash with the full stop.
}

export function formatTimeRange(
  type: AvailabilityType,
  startTime: string | null | undefined,
  endTime: string | null | undefined,
  t: Translate = italian.t,
): string {
  // The API sends seconds ("09:00:00"), the form does not.
  const start = startTime?.slice(0, 5);
  const end = endTime?.slice(0, 5);
  if (type === "live_in") {
    return start ? t("dalle {time} (convivenza)", { time: start }) : t("convivenza");
  }
  if (start && end) return `${start} – ${end}`;
  if (start) return t("dalle {time}", { time: start });
  if (end) return t("fino alle {time}", { time: end });
  return t("orario non indicato");
}

import type {
  AvailabilityType,
  Diet,
  FunctionalNeed,
  Gender,
  Relationship,
  RequestStatus,
  StepId,
} from "./types";

export interface OptionItem<T extends string> {
  value: T;
  label: string;
  description?: string;
}

export const RELATIONSHIP_OPTIONS: readonly OptionItem<Relationship>[] = [
  { value: "self", label: "Per me" },
  { value: "child", label: "Per un genitore" },
  { value: "spouse", label: "Per mio marito o mia moglie" },
  { value: "relative", label: "Per un altro familiare" },
  { value: "friend", label: "Per un amico o un vicino" },
  { value: "social_worker", label: "Sono un assistente sociale" },
  { value: "other", label: "Altro" },
];

export type NeedIconName =
  | "droplets"
  | "shirt"
  | "move"
  | "footprints"
  | "utensils"
  | "pill"
  | "moon"
  | "compass"
  | "home"
  | "chef-hat"
  | "shopping-bag"
  | "car"
  | "heart";

export interface FunctionalNeedOption {
  value: FunctionalNeed;
  label: string;
  icon: NeedIconName;
}

/** Plain-Italian functional needs (no medical jargon, no diagnoses). */
export const FUNCTIONAL_NEED_OPTIONS: readonly FunctionalNeedOption[] = [
  {
    value: "personal_hygiene",
    label: "Lavarsi",
    icon: "droplets",
  },
  {
    value: "dressing",
    label: "Vestirsi",
    icon: "shirt",
  },
  {
    value: "transfers",
    label: "Alzarsi dal letto",
    icon: "move",
  },
  {
    value: "walking_support",
    label: "Camminare",
    icon: "footprints",
  },
  {
    value: "feeding",
    label: "Mangiare",
    icon: "utensils",
  },
  {
    value: "medication_reminders",
    label: "Ricordare le medicine",
    icon: "pill",
  },
  {
    value: "night_supervision",
    label: "Presenza di notte",
    icon: "moon",
  },
  {
    value: "cognitive_support",
    label: "Memoria e orientamento",
    icon: "compass",
  },
  {
    value: "household",
    label: "Pulire la casa",
    icon: "home",
  },
  {
    value: "cooking",
    label: "Cucinare",
    icon: "chef-hat",
  },
  {
    value: "shopping_errands",
    label: "Fare la spesa",
    icon: "shopping-bag",
  },
  {
    value: "accompaniment",
    label: "Uscire di casa",
    icon: "car",
  },
  {
    value: "companionship",
    label: "Compagnia e ascolto",
    icon: "heart",
  },
];

export const CARE_TYPE_OPTIONS: readonly OptionItem<AvailabilityType>[] = [
  {
    value: "live_in",
    label: "Convivenza",
    description: "La badante vive in casa.",
  },
  {
    value: "day",
    label: "Di giorno",
    description: "Molte ore di giorno, senza dormire in casa.",
  },
  {
    value: "night",
    label: "Di notte",
    description: "Dalla sera al mattino.",
  },
  {
    value: "hourly",
    label: "A ore",
    description: "Poche ore, nei giorni che scegli tu.",
  },
];

export interface WeekdayOption {
  value: number;
  label: string;
  shortLabel: string;
}

export const WEEKDAY_OPTIONS: readonly WeekdayOption[] = [
  { value: 1, label: "Lunedì", shortLabel: "Lun" },
  { value: 2, label: "Martedì", shortLabel: "Mar" },
  { value: 3, label: "Mercoledì", shortLabel: "Mer" },
  { value: 4, label: "Giovedì", shortLabel: "Gio" },
  { value: 5, label: "Venerdì", shortLabel: "Ven" },
  { value: 6, label: "Sabato", shortLabel: "Sab" },
  { value: 7, label: "Domenica", shortLabel: "Dom" },
];

/** Spoken languages only (ISO 639-1): never nationality or ethnicity. */
export const LANGUAGE_OPTIONS: readonly OptionItem<string>[] = [
  { value: "it", label: "Italiano" },
  { value: "en", label: "Inglese" },
  { value: "fr", label: "Francese" },
  { value: "de", label: "Tedesco" },
  { value: "es", label: "Spagnolo" },
  { value: "ro", label: "Rumeno" },
  { value: "uk", label: "Ucraino" },
  { value: "ru", label: "Russo" },
  { value: "pl", label: "Polacco" },
  { value: "sq", label: "Albanese" },
  { value: "ar", label: "Arabo" },
  { value: "zh", label: "Cinese" },
  { value: "pt", label: "Portoghese" },
];

export const DIET_OPTIONS: readonly OptionItem<Diet>[] = [
  { value: "low_salt", label: "Povera di sale" },
  { value: "diabetic", label: "Attenta agli zuccheri" },
  { value: "soft_food", label: "Cibi morbidi" },
  { value: "gluten_free", label: "Senza glutine" },
  { value: "vegetarian", label: "Vegetariana" },
  { value: "vegan", label: "Vegana" },
  { value: "no_pork", label: "Senza carne di maiale" },
  { value: "halal", label: "Halal" },
  { value: "kosher", label: "Kosher" },
];

export interface IntimateCareOption {
  value: Gender | null;
  label: string;
}

export const INTIMATE_CARE_OPTIONS: readonly IntimateCareOption[] = [
  { value: null, label: "Nessuna preferenza" },
  { value: "female", label: "Preferisco una donna" },
  { value: "male", label: "Preferisco un uomo" },
  { value: "other", label: "Altra preferenza" },
];

export const STEP_SUMMARY_TITLE: Record<StepId, string> = {
  relationship: "Per chi cerchi assistenza",
  recipient_identity: "Persona assistita",
  municipality: "Dove serve l'assistenza",
  needs: "In cosa serve aiuto",
  care_type: "Tipo di presenza",
  schedule: "Giorni e orari",
  period: "Periodo di assistenza",
  private_room: "Stanza per la badante",
  languages: "Lingue parlate",
  habits: "Abitudini da rispettare",
  home: "Animali, fumo e auto",
  intimate_care: "Preferenza per la cura intima",
  free_text: "Note aggiuntive",
  contact: "I tuoi dati di contatto",
  consent: "Consenso ai dati sulla salute",
  summary: "Riepilogo",
};

export const REQUEST_STATUS_DESCRIPTION: Record<RequestStatus, string> = {
  submitted:
    "Abbiamo ricevuto la tua richiesta. Un operatore ti contatterà presto per confermare i dettagli e il consenso.",
  in_review:
    "Un operatore ha preso in carico la tua richiesta e sta preparando la ricerca delle badanti più adatte.",
  matching: "Stiamo confrontando la tua richiesta con le badanti verificate nella tua zona.",
  proposed:
    "Abbiamo individuato le migliori proposte: un operatore le sta controllando prima di inviartele.",
  outcome_sent:
    "L'operatore ti ha inviato una proposta. Controlla la tua email o attendi la telefonata concordata.",
  placed:
    "Ottima notizia: avete confermato la scelta della badante. L'operatore resta a disposizione per il supporto.",
  closed: "Questa richiesta è stata chiusa. Se hai bisogno di nuovo aiuto puoi inviarne una nuova.",
  cancelled:
    "Questa richiesta è stata annullata: non stiamo più cercando una badante. Se ne hai di nuovo bisogno puoi inviarne una nuova.",
};

export const STATUS_TIMELINE_ORDER: readonly RequestStatus[] = [
  "submitted",
  "in_review",
  "matching",
  "proposed",
  "outcome_sent",
  "placed",
];

export function labelForRelationship(value: Relationship | ""): string {
  return RELATIONSHIP_OPTIONS.find((item) => item.value === value)?.label ?? "Non indicato";
}

export function labelForNeed(value: FunctionalNeed): string {
  return FUNCTIONAL_NEED_OPTIONS.find((item) => item.value === value)?.label ?? value;
}

export function labelForCareType(value: AvailabilityType | ""): string {
  return CARE_TYPE_OPTIONS.find((item) => item.value === value)?.label ?? "Non indicato";
}

export function labelForLanguage(code: string): string {
  return LANGUAGE_OPTIONS.find((item) => item.value === code)?.label ?? code.toUpperCase();
}

export function labelForDiet(value: Diet): string {
  return DIET_OPTIONS.find((item) => item.value === value)?.label ?? value;
}

export function labelForIntimateCare(value: Gender | null): string {
  return INTIMATE_CARE_OPTIONS.find((item) => item.value === value)?.label ?? "Nessuna preferenza";
}

export function labelForWeekday(day: number): string {
  return WEEKDAY_OPTIONS.find((item) => item.value === day)?.label ?? String(day);
}

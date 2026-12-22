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
  { value: "self", label: "Per me stesso / me stessa" },
  { value: "child", label: "Per un genitore (sono figlio/a)" },
  { value: "spouse", label: "Per mio marito / mia moglie" },
  { value: "relative", label: "Per un altro familiare" },
  { value: "friend", label: "Per un amico o una persona vicina" },
  { value: "social_worker", label: "Sono un assistente sociale o un ente" },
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
  description: string;
  icon: NeedIconName;
}

/** Plain-Italian functional needs (no medical jargon, no diagnoses). */
export const FUNCTIONAL_NEED_OPTIONS: readonly FunctionalNeedOption[] = [
  {
    value: "personal_hygiene",
    label: "Igiene personale",
    description: "Aiuto per lavarsi, fare la doccia o andare in bagno.",
    icon: "droplets",
  },
  {
    value: "dressing",
    label: "Vestirsi e svestirsi",
    description: "Supporto quotidiano per cambiarsi e prepararsi.",
    icon: "shirt",
  },
  {
    value: "transfers",
    label: "Alzarsi dal letto o dalla sedia",
    description: "Aiuto nei movimenti tra letto, poltrona o sedia.",
    icon: "move",
  },
  {
    value: "walking_support",
    label: "Camminare in sicurezza",
    description: "Sostegno negli spostamenti in casa o per brevi passeggiate.",
    icon: "footprints",
  },
  {
    value: "feeding",
    label: "Aiuto durante i pasti",
    description: "Sostegno nel tagliare il cibo o mangiare con calma.",
    icon: "utensils",
  },
  {
    value: "medication_reminders",
    label: "Ricordare le medicine",
    description: "Promemoria puntuali secondo le indicazioni del medico o della famiglia.",
    icon: "pill",
  },
  {
    value: "night_supervision",
    label: "Presenza e attenzione di notte",
    description: "Controllo notturno in caso di risvegli o necessità.",
    icon: "moon",
  },
  {
    value: "cognitive_support",
    label: "Orientamento e memoria",
    description: "Aiuto gentile per orientarsi nella giornata e nelle abitudini.",
    icon: "compass",
  },
  {
    value: "household",
    label: "Cura della casa",
    description: "Pulizie quotidiane, riordino e bucato.",
    icon: "home",
  },
  {
    value: "cooking",
    label: "Preparare i pasti",
    description: "Cucinare pranzo e cena seguendo le abitudini di casa.",
    icon: "chef-hat",
  },
  {
    value: "shopping_errands",
    label: "Spesa e commissioni",
    description: "Fare la spesa, andare in farmacia o sbrigare piccole commissioni.",
    icon: "shopping-bag",
  },
  {
    value: "accompaniment",
    label: "Accompagnamento fuori casa",
    description: "Accompagnare a visite, appuntamenti o passeggiate.",
    icon: "car",
  },
  {
    value: "companionship",
    label: "Compagnia e ascolto",
    description: "Fare conversazione, leggere insieme e tenere compagnia.",
    icon: "heart",
  },
];

export const CARE_TYPE_OPTIONS: readonly OptionItem<AvailabilityType>[] = [
  {
    value: "live_in",
    label: "Convivenza",
    description: "La badante vive nella stessa casa, con riposi concordati.",
  },
  {
    value: "day",
    label: "Di giorno",
    description: "Presenza durante le ore diurne, senza dormire in casa.",
  },
  {
    value: "night",
    label: "Di notte",
    description: "Presenza e assistenza durante le ore notturne.",
  },
  {
    value: "hourly",
    label: "A ore",
    description: "Interventi mirati in giorni e fasce orarie specifiche.",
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
  { value: "soft_food", label: "Cibi morbidi o facili da masticare" },
  { value: "gluten_free", label: "Senza glutine" },
  { value: "vegetarian", label: "Vegetariana" },
  { value: "vegan", label: "Vegana" },
  { value: "no_pork", label: "Senza carne di maiale" },
  { value: "halal", label: "Alimentazione halal" },
  { value: "kosher", label: "Alimentazione kosher" },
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
  municipality: "Comune di residenza",
  needs: "Bisogni di assistenza",
  care_type: "Tipo di presenza",
  schedule: "Giorni e orari",
  period: "Periodo di assistenza",
  private_room: "Stanza privata per la badante",
  languages: "Lingue parlate",
  diet_cooking: "Dieta e abitudini a tavola",
  religious_practices: "Pratiche religiose da rispettare",
  pets: "Animali in casa",
  smoking: "Fumo in casa",
  driver: "Patente di guida",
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

import type { components } from "@/lib/api/client";

type Schema = components["schemas"];
export type Caregiver = Schema["CaregiverOut"];
export type Status = Caregiver["status"];

export const statusLabel: Record<Status, string> = {
  candidate: "Candidata",
  active: "Attiva",
  busy: "Occupata",
  suspended: "Sospesa",
  rejected: "Rifiutata",
};

export const languageLevel: Record<Schema["LanguageLevel"], string> = {
  basic: "Base",
  intermediate: "Intermedio",
  fluent: "Fluente",
  native: "Madrelingua",
};

export const qualificationLabel: Record<Schema["QualificationType"], string> = {
  regional_family_assistant: "Assistente familiare regionale",
  oss: "Operatore socio-sanitario (OSS)",
  regional_register: "Registro regionale",
  municipal_register: "Registro comunale",
  uni_11766: "Certificazione UNI 11766",
  first_aid: "Primo soccorso",
  other: "Altra qualifica",
};

export const skillLabel: Record<Schema["Skill"], string> = {
  personal_care: "Igiene e cura della persona",
  mobility: "Mobilizzazione e trasferimenti",
  nutrition: "Alimentazione e preparazione dei pasti",
  household: "Cura della casa",
  supervision: "Sorveglianza, anche notturna",
  companionship: "Compagnia e relazione",
  accompaniment: "Accompagnamento (visite, commissioni)",
  dementia: "Demenza / Alzheimer",
  parkinson: "Parkinson",
  bedridden: "Persona allettata",
  post_stroke: "Esiti di ictus",
  disability: "Disabilità",
  end_of_life: "Fine vita",
};

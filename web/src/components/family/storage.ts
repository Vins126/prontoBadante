import { parseAddress } from "@/components/address/address";

import {
  DEFAULT_DRAFT,
  type Diet,
  type FamilyFormDraft,
  type FunctionalNeed,
  type SelectedMunicipality,
  type StepId,
  type StoredWizardState,
} from "./types";
import {
  VALID_CARE_TYPES,
  VALID_DIETS,
  VALID_GENDERS,
  VALID_NEEDS,
  VALID_RELATIONSHIPS,
  getActiveSteps,
} from "./validation";

export const FAMILY_DRAFT_STORAGE_KEY = "pb:family-request-draft:v1";

/** Questions that were on their own screen before #82: a draft saved there opens on the new one. */
const MERGED_STEPS: Readonly<Record<string, StepId>> = {
  diet_cooking: "habits",
  religious_practices: "habits",
  pets: "home",
  smoking: "home",
  driver: "home",
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function asString(value: unknown, fallback = ""): string {
  return typeof value === "string" ? value.replace(/\0/g, "") : fallback;
}

function asBool(value: unknown, fallback = false): boolean {
  return typeof value === "boolean" ? value : fallback;
}

function parseMunicipality(value: unknown): SelectedMunicipality | null {
  if (!isRecord(value)) return null;
  const istat_code = asString(value.istat_code);
  const name = asString(value.name);
  const province = asString(value.province);
  const cap = asString(value.cap);
  if (!/^\d{6}$/.test(istat_code) || !name.trim()) return null;
  return { istat_code, name, province, cap };
}

function sanitizeDraft(raw: unknown): FamilyFormDraft {
  if (!isRecord(raw)) return { ...DEFAULT_DRAFT };

  const rawRelationship = asString(raw.relationship);
  const relationship = VALID_RELATIONSHIPS.has(rawRelationship as never)
    ? (rawRelationship as FamilyFormDraft["relationship"])
    : "";

  const rawCareType = asString(raw.careType);
  const careType = VALID_CARE_TYPES.has(rawCareType as never)
    ? (rawCareType as FamilyFormDraft["careType"])
    : "";

  const functionalNeeds = Array.isArray(raw.functionalNeeds)
    ? Array.from(
        new Set(
          raw.functionalNeeds.filter(
            (item): item is FunctionalNeed =>
              typeof item === "string" && VALID_NEEDS.has(item as FunctionalNeed),
          ),
        ),
      )
    : [];

  const weekdays = Array.isArray(raw.weekdays)
    ? Array.from(
        new Set(
          raw.weekdays.filter(
            (day): day is number =>
              typeof day === "number" && Number.isInteger(day) && day >= 1 && day <= 7,
          ),
        ),
      ).sort((a, b) => a - b)
    : [];

  const languages = Array.isArray(raw.languages)
    ? Array.from(
        new Set(
          raw.languages.filter(
            (code): code is string => typeof code === "string" && /^[a-z]{2}$/.test(code),
          ),
        ),
      )
    : ["it"];

  const diet = Array.isArray(raw.diet)
    ? Array.from(
        new Set(
          raw.diet.filter(
            (item): item is Diet => typeof item === "string" && VALID_DIETS.has(item as Diet),
          ),
        ),
      )
    : [];

  const rawIntimate = raw.intimateCareGenderPreference;
  const intimateCareGenderPreference =
    typeof rawIntimate === "string" && VALID_GENDERS.has(rawIntimate as never)
      ? (rawIntimate as FamilyFormDraft["intimateCareGenderPreference"])
      : null;

  const privateRoomAvailable =
    typeof raw.privateRoomAvailable === "boolean" ? raw.privateRoomAvailable : null;

  return {
    relationship,
    recipientFirstName: asString(raw.recipientFirstName),
    recipientBirthYear: asString(raw.recipientBirthYear),
    municipality: parseMunicipality(raw.municipality),
    address: parseAddress(raw.address),
    functionalNeeds,
    careType,
    weekdays,
    startTime: asString(raw.startTime),
    endTime: asString(raw.endTime),
    periodStart: asString(raw.periodStart),
    periodEnd: asString(raw.periodEnd),
    privateRoomAvailable,
    languages: languages.length > 0 ? languages : ["it"],
    diet,
    cookingHabits: asString(raw.cookingHabits),
    religiousPracticesToRespect: asString(raw.religiousPracticesToRespect),
    petsAtHome: asBool(raw.petsAtHome, false),
    smokingOk: asBool(raw.smokingOk, false),
    needsDriver: asBool(raw.needsDriver, false),
    intimateCareGenderPreference,
    freeText: asString(raw.freeText),
    requesterFirstName: asString(raw.requesterFirstName),
    requesterLastName: asString(raw.requesterLastName),
    requesterEmail: asString(raw.requesterEmail),
    requesterPhone: asString(raw.requesterPhone),
    prefersPhoneCall: asBool(raw.prefersPhoneCall, false),
    consentHealthData: asBool(raw.consentHealthData, false),
  };
}

export function loadFamilyDraft(): StoredWizardState | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.sessionStorage.getItem(FAMILY_DRAFT_STORAGE_KEY);
    if (!raw) return null;
    const parsed: unknown = JSON.parse(raw);
    if (!isRecord(parsed) || parsed.version !== 1) return null;
    const draft = sanitizeDraft(parsed.draft);
    const activeSteps = getActiveSteps(draft);
    const rawStep = asString(parsed.step);
    const savedStep = Object.hasOwn(MERGED_STEPS, rawStep) ? MERGED_STEPS[rawStep] : rawStep;
    const step = activeSteps.find((id) => id === savedStep) ?? activeSteps[0];
    return {
      version: 1,
      step,
      draft,
    };
  } catch {
    return null;
  }
}

export function saveFamilyDraft(state: StoredWizardState): void {
  if (typeof window === "undefined") return;
  try {
    window.sessionStorage.setItem(FAMILY_DRAFT_STORAGE_KEY, JSON.stringify(state));
  } catch {
    // Private browsing or quota exceeded: keep the form usable in memory.
  }
}

export function clearFamilyDraft(): void {
  if (typeof window === "undefined") return;
  try {
    window.sessionStorage.removeItem(FAMILY_DRAFT_STORAGE_KEY);
  } catch {
    // Ignore storage access errors.
  }
}

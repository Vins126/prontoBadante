/**
 * Keeps the caregiver application in this browser tab (sessionStorage), like the family form: a
 * reload does not lose eight steps of answers. The password is never stored.
 */
import {
  createEmptyAvailability,
  createEmptyLanguage,
  createEmptyQualification,
  createInitialFormState,
  withSuggestedAvailability,
  type CaregiverFormState,
} from "./form-state";
import { APPLICATION_STEPS, type StepNumber } from "./labels";

export const CAREGIVER_DRAFT_STORAGE_KEY = "pb:caregiver-application-draft:v1";

export interface StoredApplication {
  step: StepNumber;
  state: CaregiverFormState;
}

type Json = Record<string, unknown>;

function isRecord(value: unknown): value is Json {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** Copies from `saved` only the known keys that still have the type of the empty form. */
function restore<T extends object>(empty: T, saved: unknown): T {
  const result = { ...empty } as Json;
  if (!isRecord(saved)) return empty;
  for (const [key, initial] of Object.entries(empty)) {
    const value = saved[key];
    const matches =
      initial === null
        ? value === null || isRecord(value)
        : Array.isArray(initial)
          ? Array.isArray(value)
          : typeof value === typeof initial && !Array.isArray(value) && value !== null;
    if (matches) result[key] = value;
  }
  return result as T;
}

/** Row ids restart from zero after a reload: every restored row needs a new one. */
function restoreRows<T extends { id: string }>(rows: unknown[], createEmpty: () => T): T[] {
  return rows.map((row) => {
    const empty = createEmpty();
    return { ...restore(empty, row), id: empty.id };
  });
}

function toStep(value: unknown): StepNumber {
  const step = APPLICATION_STEPS.find((item) => item.number === value);
  return step ? step.number : 1;
}

/** A form state read back from the browser. The password always starts empty. */
export function restoreFormState(saved: unknown): CaregiverFormState {
  const state = restore(createInitialFormState(), saved);
  return {
    ...state,
    password: "",
    languages: restoreRows(state.languages, createEmptyLanguage),
    qualifications: restoreRows(state.qualifications, createEmptyQualification),
    availabilities: restoreRows(state.availabilities, createEmptyAvailability).map(
      withSuggestedAvailability,
    ),
  };
}

export function loadCaregiverDraft(): StoredApplication | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.sessionStorage.getItem(CAREGIVER_DRAFT_STORAGE_KEY);
    if (!raw) return null;
    const saved: unknown = JSON.parse(raw);
    if (!isRecord(saved) || !isRecord(saved.state)) return null;
    return { step: toStep(saved.step), state: restoreFormState(saved.state) };
  } catch {
    return null;
  }
}

export function saveCaregiverDraft({ state, ...position }: StoredApplication): void {
  try {
    window.sessionStorage.setItem(
      CAREGIVER_DRAFT_STORAGE_KEY,
      JSON.stringify({ ...position, state: { ...state, password: "" } }),
    );
  } catch {
    // Private browsing or quota exceeded: keep the form usable in memory.
  }
}

export function clearCaregiverDraft(): void {
  try {
    window.sessionStorage.removeItem(CAREGIVER_DRAFT_STORAGE_KEY);
  } catch {
    // Storage blocked: there is nothing to delete.
  }
}

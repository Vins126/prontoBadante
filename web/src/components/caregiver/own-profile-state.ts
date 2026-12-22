/** The caregiver's saved profile, as the shared form fields edit it, and back to the API (#88). */
import type { components } from "@/lib/api/schema";

import {
  buildCaregiverApplicationPayload,
  createInitialFormState,
  nextDraftId,
  validateStep,
  type CaregiverFormState,
  type ValidationErrors,
} from "./form-state";
import type { MunicipalityOut, StepNumber } from "./labels";

export type OwnCaregiver = components["schemas"]["CaregiverOut"];
type CaregiverProfileIn = components["schemas"]["CaregiverProfileIn"];

/** The parts of the page that can be edited, one at a time. */
export type EditableSection =
  "contacts" | "place" | "languages" | "skills" | "qualifications" | "availabilities" | "habits";

export const SECTION_STEP: Readonly<Record<EditableSection, StepNumber>> = {
  contacts: 1,
  place: 2,
  languages: 3,
  skills: 4,
  qualifications: 5,
  availabilities: 6,
  habits: 7,
};

export const isEditableSection = (value: unknown): value is EditableSection =>
  typeof value === "string" && Object.hasOwn(SECTION_STEP, value);

/** What each section sends. The rest is read again just before saving, so it is never undone. */
const SECTION_FIELDS: Readonly<Record<string, ReadonlyArray<keyof CaregiverProfileIn>>> = {
  contacts: ["phone"],
  place: ["municipality_code", "address", "max_distance_km", "has_driving_license", "has_car"],
  languages: ["languages"],
  skills: ["skills"],
  habits: ["ok_with_pets", "smoker", "cooking_styles", "diets_handled", "bio"],
};

const hourMinute = (value: string | null | undefined) => value?.slice(0, 5) ?? "";

export function formStateFromProfile(
  profile: OwnCaregiver,
  municipality: MunicipalityOut | null = null,
): CaregiverFormState {
  return {
    ...createInitialFormState(),
    first_name: profile.first_name,
    last_name: profile.last_name,
    birth_date: profile.birth_date,
    gender: profile.gender,
    email: profile.email,
    phone: profile.phone,
    municipality_code: profile.municipality_code,
    municipality,
    address: profile.address,
    max_distance_km: String(profile.max_distance_km),
    has_driving_license: profile.has_driving_license,
    has_car: profile.has_car,
    languages: profile.languages.map((item) => ({ id: nextDraftId("lang"), ...item })),
    skills: Object.fromEntries(
      profile.skills.map(({ skill, years_experience }) => [
        skill,
        { selected: true, years_experience: String(years_experience) },
      ]),
    ),
    // Saved qualifications are shown apart and never edited: the form holds only the new ones.
    qualifications: [],
    availabilities: profile.availabilities.map((item) => ({
      id: nextDraftId("avail"),
      type: item.type,
      weekdays: item.schedule.weekdays,
      start_time: hourMinute(item.schedule.start_time),
      end_time: hourMinute(item.schedule.end_time),
      start: item.period.start,
      end: item.period.end ?? "",
      min_weeks: item.min_weeks ? String(item.min_weeks) : "",
      max_weeks: item.max_weeks ? String(item.max_weeks) : "",
    })),
    ok_with_pets: profile.ok_with_pets,
    smoker: profile.smoker,
    cooking_styles: profile.cooking_styles,
    diets_handled: profile.diets_handled,
    bio: profile.bio ?? "",
    // Given with the application: it is not asked again.
    privacy_accepted: true,
  };
}

export function validateSection(
  section: EditableSection,
  state: CaregiverFormState,
): ValidationErrors {
  const errors = validateStep(SECTION_STEP[section], state);
  if (section !== "contacts") return errors;
  return errors.phone ? { phone: errors.phone } : {};
}

/** The whole profile as it is on the server now, with only this section changed. */
export function profilePayload(
  section: EditableSection,
  state: CaregiverFormState,
  current: OwnCaregiver,
): CaregiverProfileIn {
  const edited = buildCaregiverApplicationPayload(state);
  const saved = buildCaregiverApplicationPayload(formStateFromProfile(current));
  const pick = (source: CaregiverProfileIn, names: ReadonlyArray<keyof CaregiverProfileIn>) =>
    Object.fromEntries(names.map((name) => [name, source[name]])) as Partial<CaregiverProfileIn>;
  const all = Object.values(SECTION_FIELDS).flat();
  return {
    ...pick(saved, all),
    ...pick(edited, SECTION_FIELDS[section] ?? []),
  } as CaregiverProfileIn;
}

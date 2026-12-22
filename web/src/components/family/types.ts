import type { AddressIn } from "@/components/address/address";
import type { components } from "@/lib/api/schema";

export type AvailabilityType = components["schemas"]["AvailabilityType"];
export type CareRecipientIn = components["schemas"]["CareRecipientIn"];
export type CareRequestCreated = components["schemas"]["CareRequestCreated"];
export type CareRequestIn = components["schemas"]["CareRequestIn"];
export type Diet = components["schemas"]["Diet"];
export type FamilyRequestView = components["schemas"]["FamilyRequestView"];
export type FamilySessionIn = components["schemas"]["FamilySessionIn"];
export type FunctionalNeed = components["schemas"]["FunctionalNeed"];
export type Gender = components["schemas"]["Gender"];
export type MagicLinkIn = components["schemas"]["MagicLinkIn"];
export type MunicipalityOut = components["schemas"]["MunicipalityOut"];
export type OtpVerifyIn = components["schemas"]["OtpVerifyIn"];
export type Period = components["schemas"]["Period"];
export type Relationship = components["schemas"]["Relationship"];
export type RequesterIn = components["schemas"]["RequesterIn"];
export type RequestStatus = components["schemas"]["RequestStatus"];
export type Schedule = components["schemas"]["Schedule"];

export type StepId =
  | "relationship"
  | "recipient_identity"
  | "municipality"
  | "needs"
  | "care_type"
  | "schedule"
  | "period"
  | "private_room"
  | "languages"
  | "habits"
  | "home"
  | "intimate_care"
  | "free_text"
  | "contact"
  | "consent"
  | "summary";

export interface SelectedMunicipality {
  istat_code: MunicipalityOut["istat_code"];
  name: MunicipalityOut["name"];
  province: MunicipalityOut["province"];
  cap: MunicipalityOut["cap"];
}

export interface FamilyFormDraft {
  relationship: Relationship | "";
  recipientFirstName: string;
  recipientBirthYear: string;
  municipality: SelectedMunicipality | null;
  /** Null when only the municipality is known. */
  address: AddressIn | null;
  functionalNeeds: FunctionalNeed[];
  careType: AvailabilityType | "";
  weekdays: number[];
  startTime: string;
  endTime: string;
  periodStart: string;
  periodEnd: string;
  privateRoomAvailable: boolean | null;
  languages: string[];
  diet: Diet[];
  cookingHabits: string;
  religiousPracticesToRespect: string;
  petsAtHome: boolean;
  smokingOk: boolean;
  needsDriver: boolean;
  intimateCareGenderPreference: Gender | null;
  freeText: string;
  requesterFirstName: string;
  requesterLastName: string;
  requesterEmail: string;
  requesterPhone: string;
  prefersPhoneCall: boolean;
  consentHealthData: boolean;
}

export interface StoredWizardState {
  version: 1;
  step: StepId;
  draft: FamilyFormDraft;
  /** The person chose to find the answers again after closing the tab. */
  kept?: boolean;
}

export const DEFAULT_DRAFT: FamilyFormDraft = {
  relationship: "",
  recipientFirstName: "",
  recipientBirthYear: "",
  municipality: null,
  address: null,
  functionalNeeds: [],
  careType: "",
  weekdays: [],
  startTime: "",
  endTime: "",
  periodStart: "",
  periodEnd: "",
  privateRoomAvailable: null,
  languages: ["it"],
  diet: [],
  cookingHabits: "",
  religiousPracticesToRespect: "",
  petsAtHome: false,
  smokingOk: false,
  needsDriver: false,
  intimateCareGenderPreference: null,
  freeText: "",
  requesterFirstName: "",
  requesterLastName: "",
  requesterEmail: "",
  requesterPhone: "",
  prefersPhoneCall: false,
  consentHealthData: false,
};

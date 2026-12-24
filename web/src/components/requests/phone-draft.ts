import { DEFAULT_DRAFT, type FamilyFormDraft } from "@/components/family/types";
import type { components } from "@/lib/api/client";

export type PhoneDraft = components["schemas"]["PhoneDraftOut"];

const clock = (value: string | null | undefined) => value?.slice(0, 5) ?? "";

/** The answers given by voice as the start of the family form. What is missing stays empty. */
export function formDraftFromCall({
  answers,
  phone,
  municipality_name: name,
  municipality_province: province,
}: PhoneDraft): FamilyFormDraft {
  const forSelf = answers.relationship_to_recipient === "self";
  return {
    ...DEFAULT_DRAFT,
    relationship: answers.relationship_to_recipient ?? "",
    recipientFirstName:
      answers.recipient_first_name ?? (forSelf ? (answers.requester_first_name ?? "") : ""),
    recipientBirthYear: answers.birth_year ? String(answers.birth_year) : "",
    municipality:
      answers.municipality_code && name && province
        ? { istat_code: answers.municipality_code, name, province, cap: "" }
        : null,
    functionalNeeds: answers.functional_needs ?? [],
    careType: answers.care_type ?? "",
    weekdays: answers.weekdays ?? [],
    startTime: clock(answers.start_time),
    endTime: clock(answers.end_time),
    periodStart: answers.start_date ?? "",
    privateRoomAvailable: answers.private_room_available ?? null,
    requesterFirstName: answers.requester_first_name ?? "",
    requesterPhone: phone,
    prefersPhoneCall: true,
    // Asked again by the operator: the voice said yes, a person confirms it.
    consentHealthData: false,
  };
}

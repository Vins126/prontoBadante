import { timesForCareType } from "@/components/form/schedule-times";

import type { FamilyFormDraft } from "./types";

/** Fills the empty hours and start date, so that what is on screen is already an answer. */
export function withSuggestedAnswers(draft: FamilyFormDraft, todayIso: string): FamilyFormDraft {
  const hasBothTimes = draft.startTime !== "" && draft.endTime !== "";
  return {
    ...draft,
    ...(hasBothTimes ? {} : timesForCareType(draft.careType, draft.startTime, draft.endTime)),
    periodStart: draft.periodStart || todayIso,
  };
}

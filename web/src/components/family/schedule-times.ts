import type { AvailabilityType, FamilyFormDraft } from "./types";
import { isValidTime } from "./validation";

type TimedCareType = Exclude<AvailabilityType, "live_in">;

/** Starting hours: short enough to be covered by most caregivers' availability. */
export const SUGGESTED_TIMES: Readonly<Record<TimedCareType, { start: string; end: string }>> = {
  day: { start: "08:00", end: "14:00" },
  night: { start: "22:00", end: "06:00" },
  hourly: { start: "09:00", end: "12:00" },
};

const HALF_HOURS: readonly string[] = Array.from(
  { length: 48 },
  (_, i) => `${String(Math.floor(i / 2)).padStart(2, "0")}:${i % 2 === 0 ? "00" : "30"}`,
);

/** Every half hour, plus the current answer when it is another valid time. */
export function timeOptions(current: string): readonly string[] {
  if (!isValidTime(current) || HALF_HOURS.includes(current)) return HALF_HOURS;
  return [...HALF_HOURS, current].sort();
}

/** Hours to show after choosing a care type: the user's own hours are never replaced. */
export function timesForCareType(
  careType: AvailabilityType | "",
  startTime: string,
  endTime: string,
): Pick<FamilyFormDraft, "startTime" | "endTime"> {
  if (careType === "" || careType === "live_in") return { startTime, endTime };
  const suggested = SUGGESTED_TIMES[careType];
  const isSuggestion = Object.values(SUGGESTED_TIMES).some(
    (times) => times.start === startTime && times.end === endTime,
  );
  if (isSuggestion) return { startTime: suggested.start, endTime: suggested.end };
  return { startTime: startTime || suggested.start, endTime: endTime || suggested.end };
}

/** Fills the empty hours and start date, so that what is on screen is already an answer. */
export function withSuggestedAnswers(draft: FamilyFormDraft, todayIso: string): FamilyFormDraft {
  const hasBothTimes = draft.startTime !== "" && draft.endTime !== "";
  return {
    ...draft,
    ...(hasBothTimes ? {} : timesForCareType(draft.careType, draft.startTime, draft.endTime)),
    periodStart: draft.periodStart || todayIso,
  };
}

function minutes(time: string): number {
  const [hours, mins] = time.split(":").map(Number);
  return hours * 60 + mins;
}

/** Plain-language check of the chosen hours, or null when they are not a valid interval. */
export function describeTimes(
  careType: AvailabilityType | "",
  start: string,
  end: string,
): string | null {
  if (!isValidTime(start) || !isValidTime(end) || start === end) return null;
  const endsNextDay = end < start;
  if (endsNextDay && careType !== "night") return null;
  const total = minutes(end) - minutes(start) + (endsNextDay ? 24 * 60 : 0);
  const hours = Math.floor(total / 60);
  const rest = total % 60;
  const parts = [
    hours > 0 ? `${hours} ${hours === 1 ? "ora" : "ore"}` : "",
    rest > 0 ? `${rest} minuti` : "",
  ].filter(Boolean);
  return `Dalle ${start} alle ${end}${endsNextDay ? " del giorno dopo" : ""}: ${parts.join(" e ")}.`;
}

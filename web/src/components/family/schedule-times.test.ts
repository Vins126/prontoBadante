import { describe, expect, it } from "vitest";

import { describeTimes, timeOptions, timesForCareType } from "@/components/form/schedule-times";

import { withSuggestedAnswers } from "./suggested-answers";
import { DEFAULT_DRAFT } from "./types";

describe("suggested hours", () => {
  it("follow the care type until the user changes them", () => {
    expect(timesForCareType("day", "", "")).toEqual({ startTime: "08:00", endTime: "14:00" });
    expect(timesForCareType("night", "08:00", "14:00")).toEqual({
      startTime: "22:00",
      endTime: "06:00",
    });
    expect(timesForCareType("night", "20:30", "07:00")).toEqual({
      startTime: "20:30",
      endTime: "07:00",
    });
    expect(timesForCareType("live_in", "", "")).toEqual({ startTime: "", endTime: "" });
  });

  it("fill only what is empty in a saved draft", () => {
    const saved = { ...DEFAULT_DRAFT, careType: "day" as const };
    expect(withSuggestedAnswers(saved, "2026-12-22")).toMatchObject({
      startTime: "08:00",
      endTime: "14:00",
      periodStart: "2026-12-22",
      periodEnd: "",
    });
    const answered = { ...saved, startTime: "10:15", endTime: "12:00", periodStart: "2027-02-01" };
    expect(withSuggestedAnswers(answered, "2026-12-22")).toEqual(answered);
  });

  it("offers half hours and keeps another time already chosen", () => {
    expect(timeOptions("08:00")).toHaveLength(48);
    expect(timeOptions("10:15")).toContain("10:15");
    expect(timeOptions("")).not.toContain("");
  });
});

describe("describeTimes", () => {
  it.each([
    ["day", "08:00", "14:00", "Dalle 08:00 alle 14:00: 6 ore."],
    ["hourly", "09:00", "10:30", "Dalle 09:00 alle 10:30: 1 ora e 30 minuti."],
    ["night", "22:00", "06:00", "Dalle 22:00 alle 06:00 del giorno dopo: 8 ore."],
    ["day", "15:30", "12:30", null],
    ["night", "22:00", "22:00", null],
  ] as const)("%s %s-%s", (careType, start, end, text) => {
    expect(describeTimes(careType, start, end)).toBe(text);
  });
});

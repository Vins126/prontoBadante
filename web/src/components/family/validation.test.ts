import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

import { DEFAULT_DRAFT, type FamilyFormDraft } from "./types";
import { buildCareRequestPayload, findFirstInvalidStep, validateStep } from "./validation";

const TODAY = "2026-12-16";

type Schema = {
  $ref?: string;
  anyOf?: Schema[];
  type?: string;
  enum?: unknown[];
  pattern?: string;
  minLength?: number;
  maxLength?: number;
  minimum?: number;
  maximum?: number;
  minItems?: number;
  items?: Schema;
  properties?: Record<string, Schema>;
  required?: string[];
};

const openapi = JSON.parse(
  readFileSync(new URL("../../../../api/openapi.json", import.meta.url), "utf-8"),
) as { components: { schemas: Record<string, Schema> } };

/** The part of JSON Schema that `CareRequestIn` uses. Unknown properties are errors. */
function violations(value: unknown, schema: Schema, path = "$"): string[] {
  if (schema.$ref) {
    return violations(value, openapi.components.schemas[schema.$ref.split("/").pop()!], path);
  }
  if (schema.anyOf) {
    const all = schema.anyOf.map((option) => violations(value, option, path));
    return all.some((found) => found.length === 0) ? [] : all.flat();
  }
  if (schema.enum && !schema.enum.includes(value)) return [`${path}: not in enum`];
  switch (schema.type) {
    case "null":
      return value === null ? [] : [`${path}: not null`];
    case "boolean":
      return typeof value === "boolean" ? [] : [`${path}: not a boolean`];
    case "integer":
      return Number.isInteger(value) &&
        (value as number) >= (schema.minimum ?? -Infinity) &&
        (value as number) <= (schema.maximum ?? Infinity)
        ? []
        : [`${path}: not a valid integer`];
    case "string":
      return typeof value === "string" &&
        value.length >= (schema.minLength ?? 0) &&
        value.length <= (schema.maxLength ?? Infinity) &&
        (!schema.pattern || new RegExp(schema.pattern).test(value))
        ? []
        : [`${path}: not a valid string`];
    case "array":
      if (!Array.isArray(value) || value.length < (schema.minItems ?? 0)) {
        return [`${path}: not a valid array`];
      }
      return value.flatMap((item, i) => violations(item, schema.items ?? {}, `${path}[${i}]`));
    case "object": {
      if (typeof value !== "object" || value === null) return [`${path}: not an object`];
      const props = schema.properties ?? {};
      return [
        ...(schema.required ?? [])
          .filter((key) => !(key in value))
          .map((key) => `${path}.${key}: missing`),
        ...Object.entries(value).flatMap(([key, item]) =>
          props[key] ? violations(item, props[key], `${path}.${key}`) : [`${path}.${key}: unknown`],
        ),
      ];
    }
    default:
      return [];
  }
}

function makeDraft(overrides: Partial<FamilyFormDraft> = {}): FamilyFormDraft {
  return {
    ...DEFAULT_DRAFT,
    relationship: "child",
    recipientFirstName: " Anna ",
    recipientBirthYear: "1942",
    municipality: { istat_code: "037006", name: "Bologna", province: "BO", cap: "40121" },
    functionalNeeds: ["cooking", "companionship"],
    careType: "day",
    weekdays: [3, 1],
    startTime: "08:30",
    endTime: "13:00",
    periodStart: TODAY,
    requesterFirstName: "Giulia",
    requesterLastName: "Rossi",
    requesterEmail: "giulia@example.org",
    consentHealthData: true,
    ...overrides,
  };
}

describe("buildCareRequestPayload", () => {
  it.each([
    ["day, only required answers", makeDraft()],
    [
      "live-in, every optional answer",
      makeDraft({
        careType: "live_in",
        privateRoomAvailable: true,
        periodEnd: "2027-06-30",
        requesterPhone: "+39 000 1234567",
        prefersPhoneCall: true,
        diet: ["low_salt"],
        cookingHabits: "minestre",
        religiousPracticesToRespect: "messa la domenica",
        intimateCareGenderPreference: "female",
        petsAtHome: true,
        needsDriver: true,
        address: {
          street: "Via Indipendenza",
          house_number: " 5 ",
          postal_code: "40121",
          lat: 44.5,
          lon: 11.34,
        },
        freeText: "Ama passeggiare.",
      }),
    ],
  ])("matches CareRequestIn in api/openapi.json: %s", (_name, draft) => {
    const payload = buildCareRequestPayload(draft, TODAY);
    expect(violations(payload, openapi.components.schemas.CareRequestIn)).toEqual([]);
  });

  it("trims text, sorts days and sends null for empty answers", () => {
    const payload = buildCareRequestPayload(makeDraft({ freeText: "   " }), TODAY);
    expect(payload.care_recipient.first_name).toBe("Anna");
    expect(payload.schedule).toEqual({ weekdays: [1, 3], start_time: "08:30", end_time: "13:00" });
    expect(payload.free_text).toBeNull();
    expect(payload.requester.phone).toBeNull();
    expect(payload.private_room_available).toBeNull();
  });

  it("drops times and keeps the room only for live-in care", () => {
    const liveIn = buildCareRequestPayload(
      makeDraft({ careType: "live_in", privateRoomAvailable: false }),
      TODAY,
    );
    expect(liveIn.schedule.start_time).toBeNull();
    expect(liveIn.private_room_available).toBe(false);
    const day = buildCareRequestPayload(makeDraft({ privateRoomAvailable: false }), TODAY);
    expect(day.private_room_available).toBeNull();
  });

  it("never builds a payload without the health data consent", () => {
    const draft = makeDraft({ consentHealthData: false });
    expect(findFirstInvalidStep(draft, TODAY)).toBe("consent");
    expect(() => buildCareRequestPayload(draft, TODAY)).toThrow();
  });
});

describe("validateStep", () => {
  it.each([
    ["recipient_identity", { recipientFirstName: "" }, "recipientFirstName"],
    ["recipient_identity", { recipientFirstName: "a\0b" }, "recipientFirstName"],
    ["recipient_identity", { recipientBirthYear: "1899" }, "recipientBirthYear"],
    ["needs", { functionalNeeds: [] }, "functionalNeeds"],
    ["schedule", { weekdays: [] }, "weekdays"],
    ["schedule", { endTime: "08:30" }, "endTime"],
    ["period", { periodStart: "2026-12-15" }, "periodStart"],
    ["period", { periodEnd: "2026-12-15" }, "periodEnd"],
    ["private_room", { careType: "live_in" }, "privateRoomAvailable"],
    ["free_text", { freeText: "x".repeat(2001) }, "freeText"],
    ["contact", { requesterEmail: "giulia" }, "requesterEmail"],
    ["contact", { prefersPhoneCall: true }, "requesterPhone"],
    ["contact", { requesterPhone: "abc" }, "requesterPhone"],
  ] as const)("%s rejects %j", (step, overrides, field) => {
    const draft = makeDraft(overrides as Partial<FamilyFormDraft>);
    expect(validateStep(step, draft, TODAY)).toHaveProperty(field);
  });

  it.each(["day", "hourly"] as const)("%s: the end must come after the start", (careType) => {
    const draft = makeDraft({ careType, startTime: "15:30", endTime: "12:30" });
    expect(validateStep("schedule", draft, TODAY).endTime).toMatch(/dopo quello di inizio/);
  });

  it("accepts a night shift that ends the next morning", () => {
    const draft = makeDraft({ careType: "night", startTime: "21:00", endTime: "07:00" });
    expect(validateStep("schedule", draft, TODAY)).toEqual({});
  });
});

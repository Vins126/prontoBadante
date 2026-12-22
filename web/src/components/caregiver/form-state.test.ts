import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

import {
  buildCaregiverApplicationPayload,
  createEmptyAvailability,
  createEmptyLanguage,
  createEmptyQualification,
  createInitialFormState,
  normalizeServerFieldErrors,
  stepForErrorKey,
  validateAllSteps,
  validateStep,
  type CaregiverFormState,
} from "./form-state";
import type { CaregiverApplicationIn } from "./labels";

interface JsonSchema {
  type?: string;
  enum?: unknown[];
  required?: string[];
  properties?: Record<string, JsonSchema>;
  additionalProperties?: boolean;
  items?: JsonSchema;
  minLength?: number;
  maxLength?: number;
  minItems?: number;
  minimum?: number;
  maximum?: number;
  pattern?: string;
  anyOf?: JsonSchema[];
  $ref?: string;
}

interface OpenApiDoc {
  components: {
    schemas: Record<string, JsonSchema>;
  };
}

function loadOpenApi(): OpenApiDoc {
  const openApiPath = path.resolve(process.cwd(), "../api/openapi.json");
  return JSON.parse(readFileSync(openApiPath, "utf-8")) as OpenApiDoc;
}

function resolveSchema(doc: OpenApiDoc, schema: JsonSchema): JsonSchema {
  if (!schema.$ref) return schema;
  const name = schema.$ref.replace("#/components/schemas/", "");
  return doc.components.schemas[name];
}

function assertMatchesJsonSchema(
  doc: OpenApiDoc,
  rawSchema: JsonSchema,
  value: unknown,
  pathLabel = "$",
): void {
  const schema = resolveSchema(doc, rawSchema);

  if (schema.anyOf) {
    const errors: string[] = [];
    for (const branch of schema.anyOf) {
      try {
        assertMatchesJsonSchema(doc, branch, value, pathLabel);
        return;
      } catch (err) {
        errors.push(err instanceof Error ? err.message : String(err));
      }
    }
    throw new Error(`${pathLabel} did not match anyOf: ${errors.join(" | ")}`);
  }

  if (schema.enum) {
    expect(schema.enum, `${pathLabel} enum`).toContain(value);
  }

  if (schema.type === "null") {
    expect(value, `${pathLabel} must be null`).toBeNull();
    return;
  }

  if (schema.type === "boolean") {
    expect(typeof value, `${pathLabel} must be boolean`).toBe("boolean");
    return;
  }

  if (schema.type === "integer") {
    expect(Number.isInteger(value), `${pathLabel} must be integer`).toBe(true);
    const num = value as number;
    if (schema.minimum !== undefined)
      expect(num, `${pathLabel} >= ${schema.minimum}`).toBeGreaterThanOrEqual(schema.minimum);
    if (schema.maximum !== undefined)
      expect(num, `${pathLabel} <= ${schema.maximum}`).toBeLessThanOrEqual(schema.maximum);
    return;
  }

  if (schema.type === "string") {
    expect(typeof value, `${pathLabel} must be string`).toBe("string");
    const str = value as string;
    if (schema.minLength !== undefined)
      expect(str.length, `${pathLabel} minLength`).toBeGreaterThanOrEqual(schema.minLength);
    if (schema.maxLength !== undefined)
      expect(str.length, `${pathLabel} maxLength`).toBeLessThanOrEqual(schema.maxLength);
    if (schema.pattern !== undefined) {
      expect(new RegExp(schema.pattern).test(str), `${pathLabel} matches ${schema.pattern}`).toBe(
        true,
      );
    }
    return;
  }

  if (schema.type === "array") {
    expect(Array.isArray(value), `${pathLabel} must be array`).toBe(true);
    const arr = value as unknown[];
    if (schema.minItems !== undefined)
      expect(arr.length, `${pathLabel} minItems`).toBeGreaterThanOrEqual(schema.minItems);
    if (schema.items) {
      arr.forEach((item, idx) =>
        assertMatchesJsonSchema(doc, schema.items!, item, `${pathLabel}[${idx}]`),
      );
    }
    return;
  }

  if (schema.type === "object") {
    expect(
      value !== null && typeof value === "object" && !Array.isArray(value),
      `${pathLabel} must be object`,
    ).toBe(true);
    const obj = value as Record<string, unknown>;
    const props = schema.properties ?? {};
    for (const reqKey of schema.required ?? []) {
      expect(Object.hasOwn(obj, reqKey), `${pathLabel}.${reqKey} required`).toBe(true);
    }
    if (schema.additionalProperties === false) {
      for (const key of Object.keys(obj)) {
        expect(
          Object.hasOwn(props, key),
          `${pathLabel}.${key} unexpected additional property`,
        ).toBe(true);
      }
    }
    for (const [key, propSchema] of Object.entries(props)) {
      if (Object.hasOwn(obj, key) && obj[key] !== undefined) {
        assertMatchesJsonSchema(doc, propSchema, obj[key], `${pathLabel}.${key}`);
      }
    }
  }
}

function createValidSampleState(): CaregiverFormState {
  return {
    first_name: "Maria",
    last_name: "Verdi",
    birth_date: "1982-04-15",
    gender: "female",
    email: "maria.verdi@example.org",
    phone: "+39 000 1234567",
    password: "sicura-password-2026",
    municipality_code: "037006",
    municipality: {
      istat_code: "037006",
      name: "Bologna",
      province: "BO",
      cap: "40121",
    },
    address: null,
    max_distance_km: "25",
    has_driving_license: true,
    has_car: false,
    languages: [
      { id: "l1", language: "it", level: "fluent" },
      { id: "l2", language: "ro", level: "native" },
    ],
    skills: {
      personal_care: { selected: true, years_experience: "5" },
      dementia: { selected: true, years_experience: "3" },
      cooking: undefined,
    } as CaregiverFormState["skills"],
    qualifications: [
      {
        id: "q1",
        type: "oss",
        title: "Corso regionale OSS",
        issuer: "Regione Emilia-Romagna",
        issued_on: "2020-06-15",
        expires_on: "2030-06-15",
      },
    ],
    availabilities: [
      {
        id: "a1",
        type: "day",
        weekdays: [1, 2, 3, 4, 5],
        start_time: "08:00",
        end_time: "14:00",
        start: "2027-01-10",
        end: "2027-12-31",
        min_weeks: "4",
        max_weeks: "52",
      },
      {
        id: "a2",
        type: "live_in",
        weekdays: [6, 7],
        start_time: "",
        end_time: "",
        start: "2027-01-10",
        end: "",
        min_weeks: "",
        max_weeks: "",
      },
    ],
    ok_with_pets: true,
    smoker: false,
    cooking_styles: ["italiana tradizionale", "mediterranea"],
    diets_handled: ["low_salt", "diabetic"],
    bio: "Ho cinque anni di esperienza con persone anziane non autosufficienti.",
    privacy_accepted: true,
  };
}

describe("Caregiver application form state and schema payload", () => {
  it("builds a sample payload that validates strictly against the CaregiverApplicationIn OpenAPI schema", () => {
    const sample = createValidSampleState();
    const fixedNow = new Date("2026-12-16T12:00:00Z");

    expect(validateAllSteps(sample, fixedNow)).toEqual({});

    const payload: CaregiverApplicationIn = buildCaregiverApplicationPayload(sample);
    const openApi = loadOpenApi();
    assertMatchesJsonSchema(
      openApi,
      openApi.components.schemas.CaregiverApplicationIn,
      payload,
      "CaregiverApplicationIn",
    );

    expect(payload).toEqual({
      first_name: "Maria",
      last_name: "Verdi",
      birth_date: "1982-04-15",
      gender: "female",
      email: "maria.verdi@example.org",
      phone: "+39 000 1234567",
      password: "sicura-password-2026",
      municipality_code: "037006",
      address: null,
      max_distance_km: 25,
      has_driving_license: true,
      has_car: false,
      ok_with_pets: true,
      smoker: false,
      cooking_styles: ["italiana tradizionale", "mediterranea"],
      diets_handled: ["low_salt", "diabetic"],
      bio: "Ho cinque anni di esperienza con persone anziane non autosufficienti.",
      languages: [
        { language: "it", level: "fluent" },
        { language: "ro", level: "native" },
      ],
      skills: [
        { skill: "personal_care", years_experience: 5 },
        { skill: "dementia", years_experience: 3 },
      ],
      qualifications: [
        {
          type: "oss",
          title: "Corso regionale OSS",
          issuer: "Regione Emilia-Romagna",
          issued_on: "2020-06-15",
          expires_on: "2030-06-15",
        },
      ],
      availabilities: [
        {
          type: "day",
          schedule: { weekdays: [1, 2, 3, 4, 5], start_time: "08:00", end_time: "14:00" },
          period: { start: "2027-01-10", end: "2027-12-31" },
          min_weeks: 4,
          max_weeks: 52,
        },
        {
          type: "live_in",
          schedule: { weekdays: [6, 7], start_time: null, end_time: null },
          period: { start: "2027-01-10", end: null },
          min_weeks: null,
          max_weeks: null,
        },
      ],
      privacy_accepted: true,
    });

    // No forbidden fields anywhere in the serialized payload.
    const serialized = JSON.stringify(payload).toLowerCase();
    expect(serialized).not.toContain("nationality");
    expect(serialized).not.toContain("religion");
    expect(serialized).not.toContain("ethnicity");
  });

  it("blocks empty initial required steps and rejects minors, NUL bytes, huge values, and bad schedules", () => {
    const initial = createInitialFormState();
    const fixedNow = new Date("2026-12-16T12:00:00Z");

    expect(Object.keys(validateStep(1, initial, fixedNow))).toEqual(
      expect.arrayContaining([
        "first_name",
        "last_name",
        "birth_date",
        "gender",
        "email",
        "phone",
        "password",
      ]),
    );
    expect(validateStep(2, initial, fixedNow)).toHaveProperty("municipality_code");
    expect(validateStep(3, initial, fixedNow)).toHaveProperty("languages.0.language");
    expect(validateStep(3, initial, fixedNow)).toHaveProperty("languages.0.level");
    expect(validateStep(4, initial, fixedNow)).toEqual({});
    expect(validateStep(5, initial, fixedNow)).toEqual({});
    expect(validateStep(6, initial, fixedNow)).toHaveProperty("availabilities.0.type");
    expect(validateStep(7, initial, fixedNow)).toHaveProperty("privacy_accepted");

    // 17-year-old rejected, exact 18th birthday in Europe/Rome accepted.
    const minor = createValidSampleState();
    minor.birth_date = "2008-12-17";
    expect(validateStep(1, minor, fixedNow)).toHaveProperty("birth_date");

    const justAdult = createValidSampleState();
    justAdult.birth_date = "2008-12-16";
    expect(validateStep(1, justAdult, fixedNow)).toEqual({});

    // NUL characters and blank-only names/passwords rejected.
    const adversarial = createValidSampleState();
    adversarial.first_name = "Maria\0";
    adversarial.last_name = "   ";
    adversarial.password = "            ";
    const step1Errors = validateStep(1, adversarial, fixedNow);
    expect(step1Errors.first_name).toContain("caratteri non validi");
    expect(step1Errors.last_name).toBeDefined();
    expect(step1Errors.password).toBeDefined();

    // Huge values rejected.
    const huge = createValidSampleState();
    huge.password = "p".repeat(129);
    expect(validateStep(1, huge, fixedNow)).toHaveProperty("password");
    huge.max_distance_km = "301";
    expect(validateStep(2, huge, fixedNow)).toHaveProperty("max_distance_km");
    huge.skills.personal_care = { selected: true, years_experience: "61" };
    expect(validateStep(4, huge, fixedNow)).toHaveProperty("skills.personal_care.years_experience");
    huge.bio = "a".repeat(2001);
    huge.cooking_styles = ["x".repeat(41)];
    const step7Errors = validateStep(7, huge, fixedNow);
    expect(step7Errors).toHaveProperty("bio");
    expect(step7Errors).toHaveProperty("cooking_styles");

    // Duplicate languages rejected.
    const dupLang = createValidSampleState();
    dupLang.languages = [
      { ...createEmptyLanguage("a"), language: "it", level: "fluent" },
      { ...createEmptyLanguage("b"), language: "it", level: "basic" },
    ];
    expect(validateStep(3, dupLang, fixedNow)).toHaveProperty("languages.1.language");

    // Qualification expiry before issue rejected.
    const badQual = createValidSampleState();
    badQual.qualifications = [
      {
        ...createEmptyQualification("q"),
        type: "first_aid",
        issuer: "Croce Demo",
        issued_on: "2025-05-01",
        expires_on: "2025-04-30",
      },
    ];
    expect(validateStep(5, badQual, fixedNow)).toHaveProperty("qualifications.0.expires_on");

    // Overnight night shift (22:00 -> 06:00) is valid; identical start/end is rejected.
    const night = createValidSampleState();
    night.availabilities = [
      {
        ...createEmptyAvailability("n1"),
        type: "night",
        weekdays: [1, 2],
        start_time: "22:00",
        end_time: "06:00",
        start: "2027-02-01",
      },
    ];
    expect(validateStep(6, night, fixedNow)).toEqual({});

    night.availabilities[0].end_time = "22:00";
    expect(validateStep(6, night, fixedNow)).toHaveProperty("availabilities.0.schedule.end_time");

    // Period end < start and max_weeks < min_weeks and overflow weeks rejected.
    night.availabilities[0].end_time = "06:00";
    night.availabilities[0].end = "2027-01-01";
    night.availabilities[0].min_weeks = "10";
    night.availabilities[0].max_weeks = "5";
    const step6Err = validateStep(6, night, fixedNow);
    expect(step6Err).toHaveProperty("availabilities.0.period.end");
    expect(step6Err).toHaveProperty("availabilities.0.max_weeks");

    night.availabilities[0].max_weeks = "99999";
    expect(validateStep(6, night, fixedNow)).toHaveProperty("availabilities.0.max_weeks");
  });

  it("maps both Pydantic nested keys and B1 service-level error keys to the right wizard step", () => {
    const sample = createValidSampleState();
    const normalized = normalizeServerFieldErrors(
      {
        end_time: "Indica l'orario di fine per questo tipo di assistenza.",
        "skills.0.years_experience": "Deve essere al massimo 60.",
        "cooking_styles.0": "Può contenere al massimo 40 caratteri.",
        email: "Questo indirizzo email è già registrato.",
      },
      sample,
    );

    expect(normalized).toEqual({
      "availabilities.0.schedule.end_time":
        "Indica l'orario di fine per questo tipo di assistenza.",
      "skills.personal_care.years_experience": "Deve essere al massimo 60.",
      cooking_styles: "Può contenere al massimo 40 caratteri.",
      email: "Questo indirizzo email è già registrato.",
    });

    expect(stepForErrorKey("email")).toBe(1);
    expect(stepForErrorKey("municipality_code")).toBe(2);
    expect(stepForErrorKey("languages.0.language")).toBe(3);
    expect(stepForErrorKey("skills.personal_care.years_experience")).toBe(4);
    expect(stepForErrorKey("qualifications.0.expires_on")).toBe(5);
    expect(stepForErrorKey("availabilities.0.schedule.end_time")).toBe(6);
    expect(stepForErrorKey("end_time")).toBe(6);
    expect(stepForErrorKey("privacy_accepted")).toBe(7);
  });
});

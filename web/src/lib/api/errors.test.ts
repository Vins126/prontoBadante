import { describe, expect, it } from "vitest";

import {
  ApiError,
  extractFieldErrors,
  extractProblemMessage,
  isForbiddenError,
  isUnauthorizedError,
  statusFallbackMessage,
  toApiError,
  unwrap,
  unwrapVoid,
} from "./errors";

describe("API error helpers", () => {
  describe("status mapping and English suppression", () => {
    it("maps every standard HTTP status to a non-empty Italian fallback", () => {
      for (const status of [0, 400, 401, 403, 404, 409, 422, 429, 500, 501, 502, 503, 504]) {
        expect(statusFallbackMessage(status).length).toBeGreaterThan(0);
      }
      expect(extractProblemMessage(undefined, 401)).toBe(statusFallbackMessage(401));
    });

    it("never exposes raw English detail, title, or plain-text bodies to the UI", () => {
      const englishPayloads: Array<[unknown, number, string]> = [
        [{ title: "Unauthorized", detail: "Invalid email or password" }, 401, "Invalid"],
        [{ title: "Unauthorized", detail: "Not authenticated" }, 401, "Not authenticated"],
        [{ title: "Forbidden", detail: "Forbidden" }, 403, "Forbidden"],
        [{ title: "Not Found", detail: "Request not found" }, 404, "not found"],
        [{ title: "Conflict", detail: "Invalid state transition from closed" }, 409, "transition"],
        [
          { title: "Too Many Requests", detail: "Too many requests, please try again later" },
          429,
          "Too many",
        ],
        [
          { title: "Not Implemented", detail: "Not implemented yet: docs/specs/A2-totp-2fa.md" },
          501,
          "Not implemented",
        ],
        [{ title: "Internal Server Error", detail: "Database connection failed" }, 500, "Database"],
        ["Internal Server Error", 500, "Internal Server Error"],
        ["Bad Gateway", 502, "Bad Gateway"],
        [new TypeError("Failed to fetch"), 0, "Failed to fetch"],
        [{ detail: "Some brand new unexpected English message" }, 422, "unexpected English"],
      ];

      for (const [payload, status, forbiddenFragment] of englishPayloads) {
        const message = extractProblemMessage(payload, status);
        expect(message.length).toBeGreaterThan(0);
        expect(message.toLowerCase()).not.toContain(forbiddenFragment.toLowerCase());
      }
    });

    it("keeps the English detail and title on ApiError for logs only", () => {
      const apiError = toApiError(
        { title: "Unauthorized", detail: "Invalid email or password" },
        new Response(null, { status: 401 }),
      );

      expect(apiError.status).toBe(401);
      expect(apiError.message).toBe("Email o password non corretti.");
      expect(apiError.detail).toBe("Invalid email or password");
      expect(apiError.title).toBe("Unauthorized");
    });
  });

  describe("staff and auth flows", () => {
    it("maps staff auth, TOTP, role, conflict, and admin weights errors to Italian", () => {
      expect(extractProblemMessage({ detail: "Invalid email or password" }, 401)).toBe(
        "Email o password non corretti.",
      );
      expect(extractProblemMessage({ detail: "Invalid TOTP code" }, 401)).toBe(
        "Codice di verifica non valido o scaduto.",
      );
      expect(extractProblemMessage({ detail: "TOTP setup required" }, 403)).toBe(
        "Configura l'autenticazione a due fattori (2FA) per continuare.",
      );
      expect(extractProblemMessage({ detail: "Forbidden" }, 403)).toBe(
        "Non hai i permessi per eseguire questa operazione.",
      );
      expect(extractProblemMessage({ detail: "Too many login attempts" }, 429)).toBe(
        "Troppi tentativi. Attendi qualche minuto e riprova.",
      );
      expect(extractProblemMessage({ detail: "weights must sum to 1" }, 422)).toBe(
        "I pesi devono essere numeri non negativi e la loro somma deve essere 100%.",
      );
      expect(extractProblemMessage({ detail: "ccnl_level is required to approve" }, 422)).toBe(
        "Seleziona il livello CCNL per approvare la candidatura.",
      );
    });

    it("maps admin user (A3), form rule (R1) and match start (D3) errors to Italian", () => {
      const rules: Array<[string, string]> = [
        ["only operator and admin accounts can be created here", "role"],
        ["password must not be blank", "password"],
        ["password must be at most 128 characters", "password"],
        ["period.start must be today or later", "start"],
        ["full_name must be 1 to 120 characters", "full_name"],
      ];
      for (const [englishDetail, field] of rules) {
        const apiError = toApiError({ detail: englishDetail }, new Response(null, { status: 422 }));
        expect(apiError.message).not.toMatch(/[a-z]_[a-z]|must/);
        expect(Object.keys(apiError.fieldErrors)).toEqual([field]);
      }
      const formRules = {
        detail: [
          {
            type: "duplicate_weekday",
            loc: ["body", "schedule", "weekdays"],
            msg: "x",
            input: null,
          },
          { type: "invalid_expiry", loc: ["body", "qualifications", 0, "expires_on"], msg: "x" },
        ],
      };
      expect(extractFieldErrors(formRules, 422)).toEqual({
        "schedule.weekdays": "Seleziona ogni giorno una sola volta.",
        "qualifications.0.expires_on": "La data di scadenza non può precedere la data di rilascio.",
      });
      expect(extractProblemMessage({ detail: "email already registered" }, 409)).toBe(
        "Questo indirizzo email è già registrato.",
      );
      expect(
        extractProblemMessage(
          { detail: "request is submitted: matching needs in_review or proposed" },
          409,
        ),
      ).toBe("Il matching si può avviare solo su una richiesta in revisione o già proposta.");
    });

    it("maps admin weights Pydantic 422 errors with Italian criterion labels", () => {
      const body = {
        detail: [
          {
            loc: ["body", "weights", "skills_fit"],
            msg: "Input should be greater than or equal to 0",
            type: "greater_than_equal",
            ctx: { ge: 0 },
            input: -0.2,
          },
        ],
      };

      expect(extractFieldErrors(body, 422)).toEqual({
        "weights.skills_fit": "Deve essere almeno 0.",
      });
      expect(extractProblemMessage(body, 422)).toBe("Peso competenze: Deve essere almeno 0.");
    });
  });

  describe("caregiver flow (B1 / B3)", () => {
    it("maps 409 duplicate email to Italian message and email field error", () => {
      const apiError = toApiError(
        { detail: "email already registered" },
        new Response(null, { status: 409 }),
      );

      expect(apiError.message).toBe("Questo indirizzo email è già registrato.");
      expect(apiError.fieldErrors).toEqual({
        email: "Questo indirizzo email è già registrato.",
      });
      expect(apiError.detail).toBe("email already registered");
    });

    it("maps every B1 service-level 422 rule to Italian message and field", () => {
      const cases: Array<[string, string]> = [
        ["privacy_accepted must be true", "privacy_accepted"],
        ["caregiver must be at least 18 years old", "birth_date"],
        ["languages must not contain duplicates", "languages"],
        ["skills must not contain duplicates", "skills"],
        ["unknown municipality_code", "municipality_code"],
        ["live_in availability must not have end_time", "end_time"],
        ["non-live-in availability must have end_time", "end_time"],
        ["non-live-in availability must have start_time", "start_time"],
        ["start_time and end_time must differ", "end_time"],
        ["available_until must not be before available_from", "end"],
        ["max_weeks must not be less than min_weeks", "max_weeks"],
        ["qualification issuer and title: at most 200 characters", "qualifications"],
        ["cooking_styles items must be at most 40 characters", "cooking_styles"],
      ];

      for (const [englishDetail, expectedField] of cases) {
        const apiError = toApiError({ detail: englishDetail }, new Response(null, { status: 422 }));
        expect(apiError.message).not.toBe(englishDetail);
        expect(apiError.message.toLowerCase()).not.toContain("must");
        expect(apiError.fieldErrors[expectedField]).toBe(apiError.message);
        expect(apiError.detail).toBe(englishDetail);
      }
    });

    it("maps caregiver Pydantic 422 errors to Italian without leaking English msg or input", () => {
      const body = {
        detail: [
          {
            loc: ["body", "email"],
            msg: "value is not a valid email address: An email address must have an @-sign.",
            type: "value_error",
            input: "anna.rossi.invalid",
            ctx: { reason: "An email address must have an @-sign." },
          },
          {
            loc: ["body", "password"],
            msg: "String should have at least 12 characters",
            type: "string_too_short",
            input: "short-pass",
            ctx: { min_length: 12 },
          },
          {
            loc: ["body", "phone"],
            msg: "String should match pattern '^\\+?[0-9 ]{6,20}$'",
            type: "string_pattern_mismatch",
            input: "abc",
          },
          {
            loc: ["body", "qualifications", 0, "type"],
            msg: "Input should be 'oss', 'osa', 'nursing' or 'other'",
            type: "enum",
            input: "invalid",
          },
        ],
      };

      const apiError = toApiError(body, new Response(null, { status: 422 }));
      expect(apiError.fieldErrors).toEqual({
        email: "Inserisci un indirizzo email valido.",
        password: "Deve contenere almeno 12 caratteri.",
        phone: "Inserisci un numero di telefono valido.",
        "qualifications.0.type": "Seleziona un'opzione valida.",
      });
      expect(apiError.message).toBe(
        "Email: Inserisci un indirizzo email valido. " +
          "Password: Deve contenere almeno 12 caratteri. " +
          "Telefono: Inserisci un numero di telefono valido. " +
          "Tipo di qualifica: Seleziona un'opzione valida.",
      );
      // Personal data in `input` must not appear in UI messages OR log detail.
      expect(apiError.message).not.toContain("short-pass");
      expect(apiError.message).not.toContain("anna.rossi.invalid");
      expect(apiError.detail).not.toContain("short-pass");
      expect(apiError.detail).not.toContain("anna.rossi.invalid");
      expect(apiError.detail).toContain("email: value_error");
      expect(apiError.detail).toContain("password: string_too_short");
    });

    it("maps caregiver 404 profile not found and 429 rate limit", () => {
      expect(extractProblemMessage({ detail: "caregiver profile not found" }, 404)).toBe(
        "Profilo badante non trovato.",
      );
      expect(
        extractProblemMessage({ detail: "Too many applications, please try again later" }, 429),
      ).toBe("Troppi tentativi. Attendi qualche minuto e riprova.");
    });
  });

  describe("family flow (C1 / C2 / C3)", () => {
    it("disambiguates nested requester and care_recipient fields in 422 errors", () => {
      const body = {
        detail: [
          {
            loc: ["body", "requester", "first_name"],
            msg: "String should have at least 1 character",
            type: "string_too_short",
            ctx: { min_length: 1 },
            input: "",
          },
          {
            loc: ["body", "care_recipient", "first_name"],
            msg: "Field required",
            type: "missing",
          },
          {
            loc: ["body", "care_recipient", "birth_year"],
            msg: "Input should be less than or equal to 2010",
            type: "less_than_equal",
            ctx: { le: 2010 },
            input: 2020,
          },
          {
            loc: ["body", "care_recipient", "functional_needs"],
            msg: "List should have at least 1 item after validation, not 0",
            type: "too_short",
            ctx: { min_length: 1 },
            input: [],
          },
        ],
      };

      expect(extractFieldErrors(body, 422)).toEqual({
        "requester.first_name": "Campo obbligatorio.",
        "care_recipient.first_name": "Campo obbligatorio.",
        "care_recipient.birth_year": "Deve essere al massimo 2010.",
        "care_recipient.functional_needs": "Seleziona almeno un bisogno di assistenza.",
      });

      expect(extractProblemMessage(body, 422)).toBe(
        "Nome del richiedente: Campo obbligatorio. " +
          "Nome della persona assistita: Campo obbligatorio. " +
          "Anno di nascita: Deve essere al massimo 2010. " +
          "Bisogni di assistenza: Seleziona almeno un bisogno di assistenza.",
      );
    });

    it("maps every C1 service-level 422 rule and C2 magic-link/OTP 401 to Italian", () => {
      const rules: Array<[string, string]> = [
        ["consent_health_data must be true", "consent_health_data"],
        ["municipality_code does not exist", "municipality_code"],
        ["end_time must be empty for live-in care", "end_time"],
        ["end_time is required unless care is live-in", "end_time"],
        ["start_time is required unless care is live-in", "start_time"],
        ["start_time and end_time must differ", "end_time"],
        ["private_room_available is required for live-in care", "private_room_available"],
        ["period end must not be before period start", "end"],
      ];

      for (const [englishDetail, expectedField] of rules) {
        const apiError = toApiError({ detail: englishDetail }, new Response(null, { status: 422 }));
        expect(apiError.message).not.toBe(englishDetail);
        expect(apiError.message.toLowerCase()).not.toContain("must");
        expect(apiError.message.toLowerCase()).not.toContain("required");
        expect(apiError.fieldErrors[expectedField]).toBe(apiError.message);
      }

      expect(extractProblemMessage({ detail: "Invalid or expired magic link token" }, 401)).toBe(
        "Il link di accesso non è valido o è scaduto. Richiedine uno nuovo.",
      );
      expect(extractProblemMessage({ detail: "Invalid OTP code" }, 401)).toBe(
        "Codice di verifica non valido o scaduto.",
      );
    });

    it("maps NUL-character rejection and array-element language/weekday errors to Italian", () => {
      const body = {
        detail: [
          {
            loc: ["body", "free_text"],
            msg: "Value error, must not contain NUL characters",
            type: "value_error",
            input: "bad\u0000text",
          },
          {
            loc: ["body", "care_recipient", "languages", 0],
            msg: "String should match pattern '^[a-z]{2}$'",
            type: "string_pattern_mismatch",
            input: "ITA",
          },
          {
            loc: ["body", "schedule", "weekdays", 0],
            msg: "Input should be less than or equal to 7",
            type: "less_than_equal",
            ctx: { le: 7 },
            input: 9,
          },
        ],
      };

      expect(extractFieldErrors(body, 422)).toEqual({
        free_text: "Contiene caratteri non validi.",
        "care_recipient.languages.0": "Seleziona una lingua valida.",
        "schedule.weekdays.0": "Seleziona giorni della settimana validi.",
      });
      expect(extractProblemMessage(body, 422)).toBe(
        "Note aggiuntive: Contiene caratteri non validi. " +
          "Lingue: Seleziona una lingua valida. " +
          "Giorni della settimana: Seleziona giorni della settimana validi.",
      );
    });
  });

  describe("edge cases and hostile inputs", () => {
    it("never leaks unmapped English field names or unknown Pydantic types", () => {
      const body = {
        detail: [
          {
            loc: ["body", "brand_new_secret_field"],
            msg: "Some unknown English constraint failed",
            type: "custom_english_type",
          },
        ],
      };

      const message = extractProblemMessage(body, 422);
      expect(message).toBe(statusFallbackMessage(422));
      expect(message).not.toContain("brand_new_secret_field");
      expect(message).not.toContain("English");

      expect(extractFieldErrors(body, 422)).toEqual({
        brand_new_secret_field: "Valore non valido.",
      });
    });

    it("handles empty, null, NUL, huge payloads, invalid statuses, and prototype keys safely", () => {
      expect(extractProblemMessage(null, 500)).toBe(statusFallbackMessage(500));
      expect(extractProblemMessage("", 400)).toBe(statusFallbackMessage(400));
      expect(extractProblemMessage({ detail: "" }, 422)).toBe(statusFallbackMessage(422));
      expect(extractProblemMessage({ detail: [] }, 422)).toBe(statusFallbackMessage(422));
      expect(extractProblemMessage({ detail: [null, 42, {}] }, 422)).toBe(
        statusFallbackMessage(422),
      );
      expect(extractProblemMessage(undefined, Number.NaN)).toBe(
        "Si è verificato un errore imprevisto. Riprova.",
      );
      expect(extractProblemMessage(undefined, Number.POSITIVE_INFINITY)).toBe(
        "Si è verificato un errore imprevisto. Riprova.",
      );
      expect(extractProblemMessage(undefined, -1)).toBe(
        "Si è verificato un errore imprevisto. Riprova.",
      );

      // Huge detail string with NUL characters: UI stays Italian, log detail is bounded and NUL-free.
      const hugeDetail = `${"A".repeat(20_000)}\u0000tail`;
      const hugeErr = toApiError({ detail: hugeDetail }, new Response(null, { status: 500 }));
      expect(hugeErr.message).toBe(statusFallbackMessage(500));
      expect(hugeErr.detail).toBeDefined();
      expect(hugeErr.detail).not.toContain("\u0000");
      expect((hugeErr.detail ?? "").length).toBeLessThanOrEqual(501);

      // Huge validation array: bounded summary falls back to 422 message.
      const hugeArray = Array.from({ length: 200 }, (_, idx) => ({
        loc: ["body", idx === 0 ? "email" : `field_${idx}`],
        msg: "Field required",
        type: "missing",
      }));
      expect(Object.keys(extractFieldErrors({ detail: hugeArray }, 422)).length).toBe(50);

      // More than 4 distinct known fields -> concise 422 fallback banner, full fieldErrors map.
      const manyKnown = {
        detail: [
          { loc: ["body", "first_name"], type: "missing", msg: "Field required" },
          { loc: ["body", "last_name"], type: "missing", msg: "Field required" },
          { loc: ["body", "email"], type: "missing", msg: "Field required" },
          { loc: ["body", "phone"], type: "missing", msg: "Field required" },
          { loc: ["body", "password"], type: "missing", msg: "Field required" },
        ],
      };
      expect(extractProblemMessage(manyKnown, 422)).toBe(statusFallbackMessage(422));
      expect(Object.keys(extractFieldErrors(manyKnown, 422))).toHaveLength(5);

      // Prototype-pollution keys are ignored.
      const protoPayload = {
        detail: [
          { loc: ["body", "__proto__"], type: "missing", msg: "Field required" },
          { loc: ["body", "constructor"], type: "missing", msg: "Field required" },
          { loc: ["body", "toString"], type: "missing", msg: "Field required" },
        ],
      };
      const protoFields = extractFieldErrors(protoPayload, 422);
      expect(Object.hasOwn(protoFields, "__proto__")).toBe(false);
      expect(Object.hasOwn(protoFields, "constructor")).toBe(false);
      expect(extractProblemMessage(protoPayload, 422)).toBe(statusFallbackMessage(422));
    });

    it("handles json_invalid body errors and does not emit fieldErrors on 500 responses", () => {
      const jsonErr = {
        detail: [{ loc: ["body", 12], msg: "JSON decode error", type: "json_invalid" }],
      };
      expect(extractProblemMessage(jsonErr, 422)).toBe("Formato della richiesta non valido.");

      const serverErr = toApiError(
        { detail: "email already registered" },
        new Response(null, { status: 500 }),
      );
      expect(serverErr.message).toBe(statusFallbackMessage(500));
      expect(serverErr.fieldErrors).toEqual({});
    });
  });

  describe("unwrap, unwrapVoid, and ApiError guards", () => {
    it("unwraps successful JSON responses and throws Italian ApiError on failure", () => {
      const ok = unwrap({
        data: { ok: true },
        response: new Response(JSON.stringify({ ok: true }), { status: 200 }),
      });
      expect(ok).toEqual({ ok: true });

      let caught: unknown;
      try {
        unwrap({
          error: { title: "Unauthorized", detail: "Not authenticated" },
          response: new Response(null, { status: 401 }),
        });
      } catch (err) {
        caught = err;
      }

      expect(caught).toBeInstanceOf(ApiError);
      expect(isUnauthorizedError(caught)).toBe(true);
      expect(isForbiddenError(caught)).toBe(false);
      expect((caught as ApiError).message).toBe("Credenziali non valide o sessione scaduta.");
      expect((caught as ApiError).detail).toBe("Not authenticated");
      expect(extractFieldErrors(caught)).toEqual({});
    });

    it("handles 204 responses via unwrapVoid and identifies 403 errors", () => {
      expect(() =>
        unwrapVoid({
          response: new Response(null, { status: 204 }),
        }),
      ).not.toThrow();

      const forbidden = toApiError({ detail: "Forbidden" }, new Response(null, { status: 403 }));
      expect(isForbiddenError(forbidden)).toBe(true);
      expect(isUnauthorizedError(forbidden)).toBe(false);
      expect(forbidden.message).toBe("Non hai i permessi per eseguire questa operazione.");
      expect(forbidden.detail).toBe("Forbidden");
    });

    it("preserves an existing ApiError instance and exposes its fieldErrors", () => {
      const existing = new ApiError("Errore personalizzato", {
        status: 422,
        fieldErrors: { email: "Inserisci un indirizzo email valido." },
      });
      expect(toApiError(existing)).toBe(existing);
      expect(extractProblemMessage(existing, 500)).toBe("Errore personalizzato");
      expect(extractFieldErrors(existing)).toEqual({
        email: "Inserisci un indirizzo email valido.",
      });
    });
  });
});

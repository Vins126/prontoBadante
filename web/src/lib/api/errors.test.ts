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
  it("extracts RFC 9457 Problem detail over title", () => {
    expect(
      extractProblemMessage({ title: "Unauthorized", detail: "Credenziali errate" }, 401),
    ).toBe("Credenziali errate");
  });

  it("falls back to Problem title when detail is absent", () => {
    expect(extractProblemMessage({ title: "Not Implemented" }, 501)).toBe("Not Implemented");
  });

  it("extracts FastAPI 422 validation messages and field errors", () => {
    const body = {
      detail: [
        { loc: ["body", "email"], msg: "Indirizzo email non valido", type: "value_error" },
        { loc: ["body", "password"], msg: "Troppo corta", type: "string_too_short" },
      ],
    };

    expect(extractProblemMessage(body, 422)).toBe("Indirizzo email non valido; Troppo corta");
    expect(extractFieldErrors(body)).toEqual({
      email: "Indirizzo email non valido",
      password: "Troppo corta",
    });
  });

  it("returns Italian fallback messages for HTTP status codes", () => {
    for (const status of [0, 400, 401, 403, 404, 409, 422, 429, 500, 501]) {
      expect(statusFallbackMessage(status).length).toBeGreaterThan(0);
    }
    expect(extractProblemMessage(undefined, 401)).toBe(statusFallbackMessage(401));
  });

  it("unwraps successful JSON responses and throws ApiError on failure", () => {
    const ok = unwrap({
      data: { ok: true },
      response: new Response(JSON.stringify({ ok: true }), { status: 200 }),
    });
    expect(ok).toEqual({ ok: true });

    let caught: unknown;
    try {
      unwrap({
        error: { title: "Unauthorized", detail: "Sessione scaduta" },
        response: new Response(null, { status: 401 }),
      });
    } catch (err) {
      caught = err;
    }

    expect(caught).toBeInstanceOf(ApiError);
    expect(isUnauthorizedError(caught)).toBe(true);
    expect(isForbiddenError(caught)).toBe(false);
    expect((caught as ApiError).message).toBe("Sessione scaduta");
  });

  it("handles 204 responses via unwrapVoid and identifies 403 errors", () => {
    expect(() =>
      unwrapVoid({
        response: new Response(null, { status: 204 }),
      }),
    ).not.toThrow();

    const forbidden = toApiError({ detail: "Vietato" }, new Response(null, { status: 403 }));
    expect(isForbiddenError(forbidden)).toBe(true);
    expect(isUnauthorizedError(forbidden)).toBe(false);
  });
});

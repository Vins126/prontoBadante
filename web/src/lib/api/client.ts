/**
 * Typed API client. Types are GENERATED from api/openapi.json: never edit schema.d.ts by hand,
 * run `npm run api:types` after the contract changes.
 */
import createClient from "openapi-fetch";

import type { paths } from "./schema";

const LOOPBACK = new Set(["localhost", "127.0.0.1"]);

/**
 * In local development the page can be open on 127.0.0.1 with the API configured on localhost, or
 * the other way round. For the browser they are two sites and the session cookie would never be
 * sent: call the API on the host of the page.
 */
export function resolveApiBaseUrl(configured: string, pageHost: string | undefined): string {
  // "/api": same origin as the page, as in production behind nginx.
  if (configured.startsWith("/") || !pageHost || !LOOPBACK.has(pageHost)) return configured;
  const url = new URL(configured);
  if (!LOOPBACK.has(url.hostname) || url.hostname === pageHost) return configured;
  url.hostname = pageHost;
  return url.toString().replace(/\/$/, "");
}

export const API_BASE_URL = resolveApiBaseUrl(
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000",
  typeof window === "undefined" ? undefined : window.location.hostname,
);

export const api = createClient<paths>({
  baseUrl: API_BASE_URL,
  credentials: "include", // session cookie set by the API
  // Defer lookup to call time so tests can mock globalThis.fetch cleanly.
  fetch: (input) => globalThis.fetch(input),
});

/** Sent on `window` when the API answers 401: the staff area offers to sign in again. */
export const UNAUTHORIZED_EVENT = "pb:unauthorized";

api.use({
  onResponse({ response }) {
    if (response.status === 401 && typeof window !== "undefined") {
      window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
    }
  },
});

export type { components, paths } from "./schema";
export {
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
export type { OpenApiResult, ProblemBody } from "./errors";
export { useApi, useApiMutation } from "./use-api";
export type { UseApiMutationResult, UseApiOptions, UseApiResult } from "./use-api";

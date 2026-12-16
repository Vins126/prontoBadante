/**
 * Typed API client. Types are GENERATED from api/openapi.json: never edit schema.d.ts by hand,
 * run `npm run api:types` after the contract changes.
 */
import createClient from "openapi-fetch";

import type { paths } from "./schema";

export const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export const api = createClient<paths>({
  baseUrl: API_BASE_URL,
  credentials: "include", // session cookie set by the API
  // Defer lookup to call time so tests can mock globalThis.fetch cleanly.
  fetch: (input) => globalThis.fetch(input),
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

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
});

export type { components, paths } from "./schema";

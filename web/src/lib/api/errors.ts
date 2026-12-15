/**
 * Error handling utilities for API responses (RFC 9457 Problem and FastAPI validation errors).
 * All fallback messages are in Italian to match the web UI.
 */

export interface ProblemBody {
  title?: string;
  detail?: unknown;
  issue?: string | null;
}

interface ValidationItem {
  loc?: Array<string | number>;
  msg?: string;
  type?: string;
}

export function statusFallbackMessage(status: number): string {
  switch (status) {
    case 0:
      return "Impossibile contattare il server. Controlla la connessione e riprova.";
    case 400:
      return "Richiesta non valida. Controlla i dati inseriti.";
    case 401:
      return "Credenziali non valide o sessione scaduta.";
    case 403:
      return "Non hai i permessi per eseguire questa operazione.";
    case 404:
      return "Risorsa non trovata.";
    case 409:
      return "Operazione non consentita nello stato attuale.";
    case 422:
      return "Alcuni campi non sono validi. Controlla i dati inseriti.";
    case 429:
      return "Troppi tentativi. Attendi qualche minuto e riprova.";
    case 501:
      return "Funzionalità non ancora disponibile sul server.";
    default:
      if (status >= 500) {
        return "Errore interno del server. Riprova tra qualche istante.";
      }
      return "Si è verificato un errore imprevisto. Riprova.";
  }
}

export function extractFieldErrors(error: unknown): Record<string, string> {
  if (!error || typeof error !== "object") {
    return {};
  }
  const detail = (error as ProblemBody).detail;
  if (!Array.isArray(detail)) {
    return {};
  }
  const fields: Record<string, string> = {};
  for (const item of detail as ValidationItem[]) {
    if (!item || typeof item !== "object" || typeof item.msg !== "string") {
      continue;
    }
    const loc = Array.isArray(item.loc) ? item.loc : [];
    const key = loc.length > 0 ? String(loc[loc.length - 1]) : "";
    if (key && !(key in fields)) {
      fields[key] = item.msg;
    }
  }
  return fields;
}

export function extractProblemMessage(error: unknown, status = 0): string {
  if (error instanceof ApiError) {
    return error.message;
  }
  if (typeof error === "string" && error.trim().length > 0) {
    return error.trim();
  }
  if (error && typeof error === "object") {
    const body = error as ProblemBody;
    if (typeof body.detail === "string" && body.detail.trim().length > 0) {
      return body.detail.trim();
    }
    if (Array.isArray(body.detail) && body.detail.length > 0) {
      const messages = (body.detail as ValidationItem[])
        .map((item) => (typeof item?.msg === "string" ? item.msg.trim() : ""))
        .filter((msg) => msg.length > 0);
      if (messages.length > 0) {
        return messages.join("; ");
      }
    }
    if (typeof body.title === "string" && body.title.trim().length > 0) {
      return body.title.trim();
    }
  }
  return statusFallbackMessage(status);
}

export class ApiError extends Error {
  readonly status: number;
  readonly title?: string;
  readonly detail?: string;
  readonly fieldErrors: Record<string, string>;
  readonly raw: unknown;

  constructor(
    message: string,
    options: {
      status: number;
      title?: string;
      detail?: string;
      fieldErrors?: Record<string, string>;
      raw?: unknown;
    },
  ) {
    super(message);
    this.name = "ApiError";
    this.status = options.status;
    this.title = options.title;
    this.detail = options.detail;
    this.fieldErrors = options.fieldErrors ?? {};
    this.raw = options.raw;
  }
}

export function toApiError(error: unknown, response?: Response): ApiError {
  if (error instanceof ApiError) {
    return error;
  }
  const status = response?.status ?? 0;
  const body = error && typeof error === "object" ? (error as ProblemBody) : undefined;
  const title = typeof body?.title === "string" ? body.title : undefined;
  const detail = typeof body?.detail === "string" ? body.detail : undefined;
  const fieldErrors = extractFieldErrors(error);
  const message = extractProblemMessage(error, status);

  return new ApiError(message, {
    status,
    title,
    detail,
    fieldErrors,
    raw: error,
  });
}

export interface OpenApiResult<T> {
  data?: T;
  error?: unknown;
  response: Response;
}

/**
 * Unwraps an `openapi-fetch` result that returns JSON data, throwing `ApiError` on failure.
 */
export function unwrap<T>(result: OpenApiResult<T>): T {
  if (!result.response.ok || result.error !== undefined) {
    throw toApiError(result.error, result.response);
  }
  return result.data as T;
}

/**
 * Unwraps an `openapi-fetch` result for 204 No Content endpoints, throwing `ApiError` on failure.
 */
export function unwrapVoid(result: OpenApiResult<unknown>): void {
  if (!result.response.ok || result.error !== undefined) {
    throw toApiError(result.error, result.response);
  }
}

export function isUnauthorizedError(error: unknown): boolean {
  return error instanceof ApiError && error.status === 401;
}

export function isForbiddenError(error: unknown): boolean {
  return error instanceof ApiError && error.status === 403;
}

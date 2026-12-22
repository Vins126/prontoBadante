/**
 * What a staff member is typing, kept in this browser tab only (sessionStorage) so a reload or an
 * expired session does not lose it. Logout deletes everything.
 */
const PREFIX = "pb:staff:";

export function staffDraftKey(userId: string, key: string): string {
  return `${PREFIX}${userId}:${key}`;
}

/** The saved value, or undefined when there is none or it no longer has the expected shape. */
export function readStaffDraft<T>(
  storageKey: string | null,
  isValid: (value: unknown) => value is T,
): T | undefined {
  if (!storageKey || typeof window === "undefined") return undefined;
  try {
    const raw = window.sessionStorage.getItem(storageKey);
    if (raw === null) return undefined;
    const value: unknown = JSON.parse(raw);
    return isValid(value) ? value : undefined;
  } catch {
    return undefined;
  }
}

/** `undefined` deletes the draft. */
export function writeStaffDraft(storageKey: string | null, value: unknown): void {
  if (!storageKey) return;
  try {
    if (value === undefined) window.sessionStorage.removeItem(storageKey);
    else window.sessionStorage.setItem(storageKey, JSON.stringify(value));
  } catch {
    // Storage blocked or full: the page still works, without surviving a reload.
  }
}

export function clearStaffDrafts(): void {
  try {
    for (const key of Object.keys(window.sessionStorage)) {
      if (key.startsWith(PREFIX)) window.sessionStorage.removeItem(key);
    }
  } catch {
    // Storage blocked: there is nothing to delete.
  }
}

export const isString = (value: unknown): value is string => typeof value === "string";
export const isStringOrNull = (value: unknown): value is string | null =>
  value === null || isString(value);
export const isStringArray = (value: unknown): value is string[] =>
  Array.isArray(value) && value.every(isString);
export const isPositiveInteger = (value: unknown): value is number =>
  Number.isInteger(value) && (value as number) > 0;

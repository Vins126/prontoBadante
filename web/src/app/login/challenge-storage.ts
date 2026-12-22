/**
 * The step between password and code, kept for its five minutes of life in this tab: phones reload
 * the page when the person switches to the authenticator app. It opens nothing without the code.
 */
const KEY = "pb:login-challenge:v1";
const LIFETIME_MS = 5 * 60 * 1000;

export interface SavedChallenge {
  token: string;
  /** The account has no authenticator app yet: show its QR code again. */
  setup: boolean;
}

export function saveChallenge(challenge: SavedChallenge): void {
  try {
    window.sessionStorage.setItem(
      KEY,
      JSON.stringify({ ...challenge, expiresAt: Date.now() + LIFETIME_MS }),
    );
  } catch {
    // Storage blocked: a reload starts again from the password.
  }
}

export function loadChallenge(): SavedChallenge | null {
  try {
    const saved = JSON.parse(window.sessionStorage.getItem(KEY) ?? "null");
    if (typeof saved?.token !== "string" || !(saved.expiresAt > Date.now())) return null;
    return { token: saved.token, setup: saved.setup === true };
  } catch {
    return null;
  }
}

export function clearChallenge(): void {
  try {
    window.sessionStorage.removeItem(KEY);
  } catch {
    // Storage blocked: there is nothing to delete.
  }
}

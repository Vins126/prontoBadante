// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { LoginForm, getDefaultRouteForRole, getSafeNextPath } from "./login-form";

const replaceMock = vi.fn();
let mockSearchParams = new URLSearchParams();

// One object for every render, like the real router.
const router = { replace: replaceMock };

vi.mock("next/navigation", () => ({
  useRouter: () => router,
  useSearchParams: () => mockSearchParams,
}));

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

beforeEach(() => {
  replaceMock.mockReset();
  mockSearchParams = new URLSearchParams();
});

afterEach(() => {
  cleanup();
  window.sessionStorage.clear();
  vi.unstubAllGlobals();
});

describe("LoginForm helpers", () => {
  it("validates safe relative redirect paths", () => {
    expect(getSafeNextPath("/operatore/richieste/123")).toBe("/operatore/richieste/123");
    expect(getSafeNextPath("https://evil.example")).toBeNull();
    expect(getSafeNextPath("//evil.example")).toBeNull();
    expect(getSafeNextPath("/\\evil.example")).toBeNull();
    expect(getSafeNextPath("/\t/evil.example")).toBeNull();
    expect(getSafeNextPath("/\n/evil.example")).toBeNull();
    expect(getSafeNextPath("/\r\\evil.example")).toBeNull();
    expect(getSafeNextPath("/.//evil.example")).toBeNull();
    expect(getSafeNextPath("/operatore?tab=nuove#in-alto")).toBe("/operatore?tab=nuove#in-alto");
    expect(getSafeNextPath("/login")).toBeNull();
    expect(getSafeNextPath("/login?next=/admin")).toBeNull();
    expect(getSafeNextPath(null)).toBeNull();
  });

  it("maps roles to default landing routes", () => {
    expect(getDefaultRouteForRole("admin")).toBe("/admin");
    expect(getDefaultRouteForRole("operator")).toBe("/operatore");
    expect(getDefaultRouteForRole("caregiver")).toBe("/badante");
  });
});

describe("LoginForm", () => {
  it("completes the full email + password + TOTP flow using keyboard only and labels on every field", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const req = input instanceof Request ? input : new Request(input);
      const url = new URL(req.url);

      if (url.pathname === "/auth/login" && req.method === "POST") {
        const body = await req.json();
        expect(body).toEqual({
          email: "operatore@example.org",
          password: "demo-password-123",
        });
        return jsonResponse({
          requires_totp: true,
          challenge_token: "challenge-abc",
        });
      }

      if (url.pathname === "/auth/totp/setup" && req.method === "POST") {
        // Already enrolled: the API refuses a new setup.
        return jsonResponse({ detail: "Invalid TOTP code or expired challenge" }, 401);
      }

      if (url.pathname === "/auth/totp/verify" && req.method === "POST") {
        const body = await req.json();
        expect(body).toEqual({
          challenge_token: "challenge-abc",
          code: "123456",
          remember_device: false,
        });
        return new Response(null, { status: 204 });
      }

      if (url.pathname === "/auth/me" && req.method === "GET") {
        return jsonResponse({
          id: "00000000-0000-0000-0000-000000000001",
          email: "operatore@example.org",
          full_name: "Giulia Rossi",
          role: "operator",
          totp_enabled: true,
        });
      }

      throw new Error(`Unexpected request: ${req.method} ${url.pathname}`);
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<LoginForm />);

    // Every field is explicitly labeled and reachable via keyboard.
    const emailInput = screen.getByLabelText("Email");
    const passwordInput = screen.getByLabelText("Password");
    expect(emailInput).toHaveAttribute("autocomplete", "username");
    expect(passwordInput).toHaveAttribute("autocomplete", "current-password");

    // Keyboard-only credentials entry: Tab -> Email -> Tab -> Password -> Enter.
    await user.tab();
    expect(emailInput).toHaveFocus();
    await user.keyboard("operatore@example.org");
    await user.tab();
    expect(passwordInput).toHaveFocus();
    await user.keyboard("demo-password-123{Enter}");

    // TOTP step appears with an explicit label and receives focus automatically.
    const totpInput = await screen.findByLabelText("Codice di verifica (6 cifre)");
    expect(totpInput).toHaveAttribute("inputmode", "numeric");
    expect(totpInput).toHaveAttribute("autocomplete", "one-time-code");
    await waitFor(() => {
      expect(totpInput).toHaveFocus();
    });

    // Keyboard-only TOTP submission via Enter.
    await user.keyboard("123456{Enter}");

    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/operatore");
    });
  });

  it("shows the QR code right after the password for first-time staff (A2)", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const req = input instanceof Request ? input : new Request(input);
      const url = new URL(req.url);
      if (url.pathname === "/auth/login" && req.method === "POST") {
        return jsonResponse({ requires_totp: true, challenge_token: "first-challenge" });
      }
      if (url.pathname === "/auth/totp/setup" && req.method === "POST") {
        return jsonResponse({
          otpauth_uri:
            "otpauth://totp/prontoBadante:admin%40example.org?secret=JBSWY3DPEHPK3PXP&issuer=prontoBadante",
        });
      }
      if (url.pathname === "/auth/totp/verify" && req.method === "POST") {
        expect(await req.json()).toEqual({
          challenge_token: "first-challenge",
          code: "654321",
          remember_device: false,
        });
        return new Response(null, { status: 204 });
      }
      if (url.pathname === "/auth/me" && req.method === "GET") {
        return jsonResponse({
          id: "00000000-0000-0000-0000-000000000002",
          email: "admin@example.org",
          full_name: "Admin Demo",
          role: "admin",
          totp_enabled: true,
        });
      }
      throw new Error(`Unexpected request: ${req.method} ${url.pathname}`);
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<LoginForm />);
    await user.type(screen.getByLabelText("Email"), "admin@example.org");
    await user.type(screen.getByLabelText("Password"), "demo-password-123{Enter}");

    expect(await screen.findByText("Configura autenticazione 2FA")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Codice di verifica (6 cifre)"), "654321{Enter}");
    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/admin");
    });
  });

  it("shows QR code from POST /auth/totp/setup during first-time staff setup", async () => {
    const user = userEvent.setup();
    const otpauthUri =
      "otpauth://totp/prontoBadante:admin@example.org?secret=JBSWY3DPEHPK3PXP&issuer=prontoBadante";

    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const req = input instanceof Request ? input : new Request(input);
      const url = new URL(req.url);

      if (url.pathname === "/auth/login" && req.method === "POST") {
        return jsonResponse({ requires_totp: false, challenge_token: "setup-challenge" });
      }
      if (url.pathname === "/auth/me" && req.method === "GET") {
        return jsonResponse({
          id: "00000000-0000-0000-0000-000000000002",
          email: "admin@example.org",
          full_name: "Marco Bianchi",
          role: "admin",
          totp_enabled: false,
        });
      }
      if (url.pathname === "/auth/totp/setup" && req.method === "POST") {
        return jsonResponse({ otpauth_uri: otpauthUri });
      }
      if (url.pathname === "/auth/totp/verify" && req.method === "POST") {
        const body = await req.json();
        expect(body).toEqual({ challenge_token: "setup-challenge", code: "654321" });
        return new Response(null, { status: 204 });
      }

      throw new Error(`Unexpected request: ${req.method} ${url.pathname}`);
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<LoginForm />);

    await user.type(screen.getByLabelText("Email"), "admin@example.org");
    await user.type(screen.getByLabelText("Password"), "admin-password-123");
    await user.click(screen.getByRole("button", { name: "Accedi" }));

    const qrImage = await screen.findByRole("img", {
      name: /Codice QR per configurare l'app di autenticazione/i,
    });
    expect(qrImage.getAttribute("src")).toMatch(/^data:image\/svg\+xml/);
    expect(screen.getByText("JBSWY3DPEHPK3PXP")).toBeInTheDocument();

    await user.type(screen.getByLabelText("Codice di verifica (6 cifre)"), "654321");
    await user.click(screen.getByRole("button", { name: "Attiva e accedi" }));

    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/admin");
    });
  });

  it("allows staff without TOTP to proceed when /auth/totp/setup returns 501 (before A2)", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const req = input instanceof Request ? input : new Request(input);
      const url = new URL(req.url);

      if (url.pathname === "/auth/login") {
        return jsonResponse({ requires_totp: false, challenge_token: null });
      }
      if (url.pathname === "/auth/me") {
        return jsonResponse({
          id: "00000000-0000-0000-0000-000000000003",
          email: "operatore@example.org",
          full_name: "Giulia Rossi",
          role: "operator",
          totp_enabled: false,
        });
      }
      if (url.pathname === "/auth/totp/setup") {
        return jsonResponse({ title: "Not implemented", issue: "A2-totp-2fa.md" }, 501);
      }

      throw new Error(`Unexpected request: ${req.method} ${url.pathname}`);
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<LoginForm />);

    await user.type(screen.getByLabelText("Email"), "operatore@example.org");
    await user.type(screen.getByLabelText("Password"), "demo-password-123");
    await user.click(screen.getByRole("button", { name: "Accedi" }));

    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/operatore");
    });
  });

  it("shows Italian error messages for validation failures and 401/429 responses", async () => {
    const user = userEvent.setup();
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse({ detail: "Not authenticated" }, 401)) // GET /auth/me
      .mockResolvedValueOnce(jsonResponse({ detail: "Invalid email or password" }, 401))
      .mockResolvedValueOnce(jsonResponse({ title: "Too Many Requests" }, 429));
    vi.stubGlobal("fetch", fetchMock);

    render(<LoginForm />);

    // Empty submit triggers client validation in Italian and focuses email.
    await user.click(screen.getByRole("button", { name: "Accedi" }));
    expect(screen.getByText("Inserisci un indirizzo email valido.")).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toHaveFocus();
    expect(screen.getByLabelText("Email")).toHaveAttribute("aria-invalid", "true");
    expect(fetchMock).toHaveBeenCalledTimes(1); // only the check for an open session

    // Valid inputs -> 401 Italian error.
    await user.type(screen.getByLabelText("Email"), "operatore@example.org");
    await user.type(screen.getByLabelText("Password"), "wrong-password-1");
    await user.click(screen.getByRole("button", { name: "Accedi" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Email o password non corretti.");

    // Second attempt -> 429 Italian rate-limit error.
    await user.click(screen.getByRole("button", { name: "Accedi" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Troppi tentativi falliti. Attendi qualche minuto prima di riprovare.",
    );
  });

  it.each([
    [401, /browser ha bloccato i cookie/],
    [403, /ha già un'app di autenticazione/],
  ])("explains why the QR code is missing (%i)", async (status, message) => {
    const user = userEvent.setup();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = new URL(input instanceof Request ? input.url : input);
        return url.pathname === "/auth/login"
          ? jsonResponse({ requires_totp: true, challenge_token: "challenge" })
          : jsonResponse({ detail: "refused" }, status);
      }),
    );
    render(<LoginForm />);
    await user.type(screen.getByLabelText("Email"), "admin@example.org");
    await user.type(screen.getByLabelText("Password"), "demo-password-123{Enter}");
    await user.click(await screen.findByRole("button", { name: /Mostra codice QR/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent(message);
  });

  it("honors a safe ?next= parameter after authentication", async () => {
    const user = userEvent.setup();
    mockSearchParams = new URLSearchParams("next=/operatore/richieste/42");

    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const req = input instanceof Request ? input : new Request(input);
      const url = new URL(req.url);

      if (url.pathname === "/auth/login") {
        return jsonResponse({ requires_totp: false, challenge_token: null });
      }
      if (url.pathname === "/auth/me") {
        return jsonResponse({
          id: "00000000-0000-0000-0000-000000000004",
          email: "operatore@example.org",
          full_name: "Giulia Rossi",
          role: "operator",
          totp_enabled: true,
        });
      }
      throw new Error(`Unexpected request: ${req.method} ${url.pathname}`);
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<LoginForm />);
    await user.type(screen.getByLabelText("Email"), "operatore@example.org");
    await user.type(screen.getByLabelText("Password"), "demo-password-123");
    await user.click(screen.getByRole("button", { name: "Accedi" }));

    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/operatore/richieste/42");
    });
  });

  const ME = {
    id: "00000000-0000-0000-0000-000000000001",
    email: "operatore@example.org",
    full_name: "Giulia Rossi",
    role: "operator",
    totp_enabled: true,
  };

  it("does not ask to sign in again when the session is still open", async () => {
    mockSearchParams = new URLSearchParams("next=/operatore/badanti");
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse(ME)),
    );
    render(<LoginForm />);
    await waitFor(() => expect(replaceMock).toHaveBeenCalledWith("/operatore/badanti"));
  });

  it("resumes from the code after a reload and can remember the computer", async () => {
    const user = userEvent.setup();
    let verified: unknown = null;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: Request) => {
        const { pathname } = new URL(input.url);
        if (pathname === "/auth/me") return verified ? jsonResponse(ME) : jsonResponse({}, 401);
        if (pathname === "/auth/login") {
          return jsonResponse({ requires_totp: true, challenge_token: "challenge-abc" });
        }
        if (pathname === "/auth/totp/setup") return jsonResponse({}, 401);
        if (pathname === "/auth/totp/verify") {
          verified = await input.json();
          return new Response(null, { status: 204 });
        }
        throw new Error(`Unexpected request: ${pathname}`);
      }),
    );
    const first = render(<LoginForm />);
    await user.type(screen.getByLabelText("Email"), "operatore@example.org");
    await user.type(screen.getByLabelText("Password"), "demo-password-123");
    await user.click(screen.getByRole("button", { name: "Accedi" }));
    await screen.findByLabelText("Codice di verifica (6 cifre)");
    first.unmount();

    render(<LoginForm />);
    await user.type(await screen.findByLabelText("Codice di verifica (6 cifre)"), "123456");
    await user.click(screen.getByLabelText("Ricorda questo computer per 30 giorni"));
    await user.click(screen.getByRole("button", { name: "Verifica codice" }));
    await waitFor(() => expect(replaceMock).toHaveBeenCalledWith("/operatore"));
    expect(verified).toEqual({
      challenge_token: "challenge-abc",
      code: "123456",
      remember_device: true,
    });
    expect(window.sessionStorage).toHaveLength(0);
  });

  it("says that cookies are blocked instead of bouncing back to an empty form", async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: Request) => {
        const { pathname } = new URL(input.url);
        if (pathname === "/auth/login") {
          return jsonResponse({ requires_totp: true, challenge_token: "challenge-abc" });
        }
        if (pathname === "/auth/totp/verify") return new Response(null, { status: 204 });
        return jsonResponse({}, 401);
      }),
    );
    render(<LoginForm />);
    await user.type(screen.getByLabelText("Email"), "operatore@example.org");
    await user.type(screen.getByLabelText("Password"), "demo-password-123");
    await user.click(screen.getByRole("button", { name: "Accedi" }));
    await user.type(await screen.findByLabelText("Codice di verifica (6 cifre)"), "123456{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent("il browser ha bloccato i cookie");
    expect(replaceMock).not.toHaveBeenCalled();
  });
});

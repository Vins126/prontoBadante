// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "@/lib/api/client";

import { isString } from "./drafts";
import { StaffShell } from "./staff-shell";
import { useStaffDraft } from "./use-staff-draft";

const replaceMock = vi.fn();
let mockPathname = "/operatore";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: replaceMock }),
  usePathname: () => mockPathname,
}));

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

beforeEach(() => {
  replaceMock.mockReset();
  mockPathname = "/operatore";
});

afterEach(() => {
  cleanup();
  window.sessionStorage.clear();
  vi.unstubAllGlobals();
});

describe("StaffShell", () => {
  it("redirects to /login when GET /auth/me returns 401 and does not render children", async () => {
    mockPathname = "/operatore";
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse({ title: "Unauthorized" }, 401)),
    );

    render(
      <StaffShell requiredRole="staff">
        <p>Contenuto riservato</p>
      </StaffShell>,
    );

    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/login?next=%2Foperatore");
    });
    expect(screen.queryByText("Contenuto riservato")).not.toBeInTheDocument();
  });

  it("renders operator top bar without Admin nav link and supports logout", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const req = input instanceof Request ? input : new Request(input);
      const url = new URL(req.url);

      if (url.pathname === "/auth/me" && req.method === "GET") {
        return jsonResponse({
          id: "00000000-0000-0000-0000-000000000010",
          email: "operatore@example.org",
          full_name: "Giulia Rossi",
          role: "operator",
          totp_enabled: true,
        });
      }
      if (url.pathname === "/auth/logout" && req.method === "POST") {
        return new Response(null, { status: 204 });
      }
      throw new Error(`Unexpected request: ${req.method} ${url.pathname}`);
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <StaffShell requiredRole="staff">
        <main>
          <h1>Richieste da gestire</h1>
        </main>
      </StaffShell>,
    );

    expect(await screen.findByText("Giulia Rossi")).toBeInTheDocument();
    expect(screen.getByText("Operatore")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Richieste" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Badanti" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Admin" })).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Richieste da gestire" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Esci" }));
    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/login");
    });
  });

  it("renders Admin nav link when user is admin", async () => {
    mockPathname = "/admin";
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse({
          id: "00000000-0000-0000-0000-000000000011",
          email: "admin@example.org",
          full_name: "Marco Bianchi",
          role: "admin",
          totp_enabled: true,
        }),
      ),
    );

    render(
      <StaffShell requiredRole="admin">
        <main>
          <h1>Amministrazione</h1>
        </main>
      </StaffShell>,
    );

    expect(await screen.findByText("Marco Bianchi")).toBeInTheDocument();
    expect(screen.getByText("Amministratore")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Admin" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("heading", { name: "Amministrazione" })).toBeInTheDocument();
  });

  it("blocks operators from admin-only layouts", async () => {
    mockPathname = "/admin";
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse({
          id: "00000000-0000-0000-0000-000000000012",
          email: "operatore@example.org",
          full_name: "Giulia Rossi",
          role: "operator",
          totp_enabled: true,
        }),
      ),
    );

    render(
      <StaffShell requiredRole="admin">
        <p>Pannello segreto admin</p>
      </StaffShell>,
    );

    expect(await screen.findByText("Accesso non autorizzato")).toBeInTheDocument();
    expect(screen.queryByText("Pannello segreto admin")).not.toBeInTheDocument();
  });

  it("shows an Italian error message instead of English API detail when GET /auth/me fails", async () => {
    mockPathname = "/operatore";
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse({ title: "Internal Server Error", detail: "Database connection failed" }, 500),
      ),
    );

    render(
      <StaffShell requiredRole="staff">
        <p>Contenuto riservato</p>
      </StaffShell>,
    );

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Errore interno del server. Riprova tra qualche istante.");
    expect(alert).not.toHaveTextContent("Database connection failed");
    expect(alert).not.toHaveTextContent("Internal Server Error");
  });

  function Note() {
    const [note, setNote] = useStaffDraft("test:note", "", isString);
    return <textarea aria-label="Nota" value={note} onChange={(e) => setNote(e.target.value)} />;
  }

  it("keeps the page and what was typed when the session expires, until the next login", async () => {
    const user = userEvent.setup();
    let signedIn = true;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: Request) => {
        if (new URL(input.url).pathname === "/auth/logout") {
          return new Response(null, { status: 204 });
        }
        return signedIn
          ? jsonResponse({
              id: "00000000-0000-0000-0000-000000000010",
              email: "operatore@example.org",
              full_name: "Giulia Rossi",
              role: "operator",
              totp_enabled: true,
            })
          : jsonResponse({ detail: "Not authenticated" }, 401);
      }),
    );
    const shell = (
      <StaffShell>
        <Note />
      </StaffShell>
    );
    const first = render(shell);
    await user.type(await screen.findByLabelText("Nota"), "Chiamare domani");

    signedIn = false;
    // `act` also flushes the effect that listens for the return to this tab.
    await act(async () => {
      await api.GET("/requests");
    });
    expect(await screen.findByRole("alert")).toHaveTextContent("La sessione è scaduta");
    expect(screen.getByLabelText("Nota")).toHaveValue("Chiamare domani");
    expect(replaceMock).not.toHaveBeenCalled();

    signedIn = true;
    window.dispatchEvent(new Event("focus"));
    await waitFor(() => expect(screen.queryByRole("alert")).not.toBeInTheDocument());

    // A reload restores the draft; signing out deletes it.
    first.unmount();
    render(shell);
    expect(await screen.findByLabelText("Nota")).toHaveValue("Chiamare domani");
    await user.click(screen.getByRole("button", { name: "Esci" }));
    await waitFor(() => expect(replaceMock).toHaveBeenCalledWith("/login"));
    expect(window.sessionStorage).toHaveLength(0);
  });
});

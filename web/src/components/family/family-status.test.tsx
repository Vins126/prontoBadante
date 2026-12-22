// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, describe, expect, it, vi } from "vitest";

import { FamilyStatus } from "./family-status";

const VIEW = {
  id: "11111111-1111-1111-1111-111111111111",
  status: "matching",
  status_label_it: "Ricerca in corso",
  updated_at: "2026-12-16T10:00:00Z",
};

type Handler = (req: Request) => Response | Promise<Response>;

function stubApi(routes: Record<string, Handler>) {
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (req: Request) => {
      const key = `${req.method} ${new URL(req.url).pathname}`;
      calls.push(key);
      return routes[key](req);
    }),
  );
  return calls;
}

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });

async function expectAccessible(container: Element) {
  const { violations } = await axe.run(container, {
    rules: { "color-contrast": { enabled: false }, region: { enabled: false } },
  });
  expect(violations.filter((v) => v.impact === "serious" || v.impact === "critical")).toEqual([]);
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

describe("FamilyStatus", () => {
  it("does not ask for another link when the link is valid but the cookie is refused", async () => {
    window.history.replaceState(null, "", "/richiesta/stato?token=secret-token");
    stubApi({
      "POST /family/session": () => new Response(null, { status: 204 }),
      "GET /family/request": () => json({ detail: "not authenticated" }, 401),
    });
    render(<FamilyStatus />);
    expect(await screen.findByRole("alert")).toHaveTextContent("il browser blocca i cookie");
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Riprova" })).toBeInTheDocument();
  });

  it("exchanges the token, removes it from the address and shows the status", async () => {
    window.history.replaceState(null, "", "/richiesta/stato?token=secret-token");
    let sentToken: unknown;
    const calls = stubApi({
      "POST /family/session": async (req) => {
        sentToken = await req.json();
        return new Response(null, { status: 204 });
      },
      "GET /family/request": () => json(VIEW),
    });
    const { container } = render(<FamilyStatus />);
    expect(window.location.href).not.toContain("token");
    expect(await screen.findByRole("heading", { level: 2 })).toHaveTextContent("Ricerca in corso");
    expect(sentToken).toEqual({ token: "secret-token" });
    expect(calls).toEqual(["POST /family/session", "GET /family/request"]);
    expect(screen.getByText("In lavorazione").closest("li")).toHaveTextContent("(fatto)");
    await expectAccessible(container);
  });

  it("offers a new link when the old one is refused", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", "/richiesta/stato?token=old");
    const calls = stubApi({
      "POST /family/session": () => json({ detail: "Invalid or expired magic link" }, 401),
      "POST /family/magic-link": () => new Response(null, { status: 202 }),
    });
    const { container } = render(<FamilyStatus />);
    expect(await screen.findByRole("heading", { level: 2 })).toHaveTextContent(
      "Questo link non è più valido",
    );
    await expectAccessible(container);

    await user.click(screen.getByRole("button", { name: "Mandami il link" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Inserisci un indirizzo email valido");
    await user.type(screen.getByLabelText("La tua email"), "giulia@example.org");
    await user.click(screen.getByRole("button", { name: "Mandami il link" }));
    // Same words whether the email exists or not.
    expect(await screen.findByRole("status")).toHaveTextContent("Se c'è una richiesta aperta");
    expect(calls).toEqual(["POST /family/session", "POST /family/magic-link"]);
  });

  it("uses the open session without a token, and can retry after an error", async () => {
    const user = userEvent.setup();
    let attempts = 0;
    stubApi({
      "GET /family/request": () =>
        ++attempts === 1
          ? json({ detail: "x" }, 500)
          : json({ ...VIEW, status: "cancelled", status_label_it: "Annullata" }),
    });
    render(<FamilyStatus />);
    await user.click(await screen.findByRole("button", { name: "Riprova" }));
    expect(await screen.findByRole("heading", { name: "Annullata" })).toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Passaggi della richiesta" })).toBeNull();
  });
});

// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { CareRequestOut } from "./labels";
import { RequestDetail } from "./request-detail";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

// It loads its own data: request-diary.test.tsx.
vi.mock("./request-diary", () => ({ RequestDiary: () => null }));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const REQUEST_ID = "11111111-1111-1111-1111-111111111111";

function makeFixture(overrides: Partial<CareRequestOut> = {}): CareRequestOut {
  return {
    id: REQUEST_ID,
    status: "submitted",
    municipality_name: "Bologna",
    requester: {
      first_name: "Laura",
      last_name: "Bianchi",
      email: "laura.bianchi@example.org",
      phone: "+39 000 1234567",
      relationship_to_recipient: "child",
      prefers_phone_call: true,
    },
    care_recipient: {
      first_name: "Giovanni",
      birth_year: 1938,
      municipality_code: "037006",
      functional_needs: ["personal_hygiene", "cooking", "companionship"],
      languages: ["it", "en"],
      diet: ["low_salt"],
      cooking_habits: "Cucina emiliana leggera",
      religious_practices_to_respect: "Messa la domenica",
      pets_at_home: true,
      smoking_ok: false,
    },
    care_type: "day",
    schedule: {
      weekdays: [1, 2, 3, 4, 5],
      start_time: "08:30:00",
      end_time: "13:30:00",
    },
    period: {
      start: "2027-01-15",
      end: null,
    },
    private_room_available: null,
    needs_driver: true,
    intimate_care_gender_preference: "female",
    free_text: "Mio padre ama fare una breve passeggiata al parco ogni mattina.",
    consent_declared_at: "2026-12-15T10:00:00Z",
    consent_confirmed_at: null,
    cost: null,
    created_at: "2026-12-15T10:00:00Z",
    can_be_replaced: false,
    replaces_request_id: null,
    replacement_type: null,
    replacements: [],
    ...overrides,
  };
}

describe("RequestDetail", () => {
  it("shows staff the full address when the family gave it", async () => {
    const fixture = makeFixture();
    const address = {
      street: "Via Indipendenza",
      house_number: "5",
      postal_code: "40121",
      lat: 44.5,
      lon: 11.34,
    };
    const care_recipient = { ...fixture.care_recipient, address };
    vi.stubGlobal("fetch", async () => jsonResponse({ ...fixture, care_recipient }));
    render(<RequestDetail requestId={REQUEST_ID} />);
    expect(await screen.findByText("Via Indipendenza 5, 40121 Bologna")).toBeInTheDocument();
    expect(screen.getByText("Indirizzo")).toBeInTheDocument();
  });

  it("renders Italian highlights, schedule, preferences, quoted free text, and transitions consent -> Trova badanti", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const req = input instanceof Request ? input : new Request(input);
      const url = new URL(req.url);

      if (url.pathname === `/requests/${REQUEST_ID}` && req.method === "GET") {
        return jsonResponse(makeFixture());
      }
      if (
        url.pathname === `/requests/${REQUEST_ID}/consent-confirmation` &&
        req.method === "POST"
      ) {
        return jsonResponse({
          id: REQUEST_ID,
          status: "in_review",
          care_type: "day",
          municipality_code: "037006",
          municipality_name: "Bologna",
          prefers_phone_call: true,
          created_at: "2026-12-15T10:00:00Z",
          assigned_operator_id: "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
        });
      }
      if (url.pathname === `/requests/${REQUEST_ID}/matches` && req.method === "POST") {
        return jsonResponse(
          {
            match_id: "99999999-9999-9999-9999-999999999999",
            job_id: "88888888-8888-8888-8888-888888888888",
          },
          202,
        );
      }
      throw new Error(`Unexpected request: ${req.method} ${url.pathname}`);
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<RequestDetail requestId={REQUEST_ID} />);

    // Header, status badge and Chiamare badge
    expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent(
      "Richiesta #11111111",
    );
    expect(screen.getByText("Ricevuta")).toBeInTheDocument();
    expect(screen.getByText("Chiamare")).toBeInTheDocument();

    // Punti salienti, schedule, preferences and quoted free text
    expect(screen.getByRole("heading", { name: "Punti salienti" })).toBeInTheDocument();
    expect(screen.getByText(/Persona assistita: Giovanni/)).toHaveTextContent("Comune: Bologna");
    expect(screen.getByText("Comune")).toBeInTheDocument();
    expect(screen.getByText("Bologna")).toBeInTheDocument();
    expect(screen.getByRole("main")).not.toHaveTextContent(/ISTAT|037006/);
    expect(screen.getByText("Lun–Ven")).toBeInTheDocument();
    expect(screen.getByText("08:30 – 13:30")).toBeInTheDocument();
    expect(screen.getByText("Igiene personale")).toBeInTheDocument();
    expect(screen.getByText("Cucina emiliana leggera")).toBeInTheDocument();
    expect(screen.getByText("Messa la domenica")).toBeInTheDocument();

    const quote = screen.getByText(
      "Mio padre ama fare una breve passeggiata al parco ogni mattina.",
    );
    expect(quote.tagName).toBe("BLOCKQUOTE");

    // Before consent confirmation: Trova badanti is disabled
    const matchButton = screen.getByRole("button", { name: "Trova badanti" });
    expect(matchButton).toBeDisabled();

    // Confirm consent -> transitions to in_review and enables Trova badanti
    const consentButton = screen.getByRole("button", {
      name: "Confermo il consenso raccolto al telefono",
    });
    await user.click(consentButton);

    await waitFor(() => {
      expect(screen.getByText("In lavorazione")).toBeInTheDocument();
    });
    expect(
      screen.queryByRole("button", { name: "Confermo il consenso raccolto al telefono" }),
    ).not.toBeInTheDocument();
    expect(matchButton).toBeEnabled();

    // Start matching (D3 contract)
    await user.click(matchButton);

    await waitFor(() => {
      expect(screen.getByText("Ricerca in corso")).toBeInTheDocument();
    });
    expect(matchButton).toBeDisabled();
    expect(screen.getByRole("link", { name: "Apri scheda proposta" })).toHaveAttribute(
      "href",
      `/operatore/richieste/${REQUEST_ID}/match/99999999-9999-9999-9999-999999999999?job=88888888-8888-8888-8888-888888888888`,
    );
  });

  it.each([
    ["the newest run", [{ id: "new" }, { id: "old" }], "new"],
    [
      "the accepted proposal over a later run",
      [{ id: "new" }, { id: "old", sent_at: "2026-12-16T11:00:00Z", outcome: "accepted" }],
      "old",
    ],
    [
      "the newest run after a refusal",
      [{ id: "new" }, { id: "old", sent_at: "2026-12-16T11:00:00Z", outcome: "declined" }],
      "new",
    ],
  ])("links back to %s on a later visit", async (_case, runs, expected) => {
    vi.stubGlobal("fetch", async (input: Request) =>
      new URL(input.url).pathname.endsWith("/matches")
        ? jsonResponse(
            runs.map((run) => ({
              sent_at: null,
              outcome: null,
              created_at: "2026-12-16T10:00:00Z",
              ...run,
            })),
          )
        : jsonResponse(makeFixture({ status: "placed" })),
    );
    render(<RequestDetail requestId={REQUEST_ID} />);

    expect(await screen.findByRole("link", { name: "Apri scheda proposta" })).toHaveAttribute(
      "href",
      `/operatore/richieste/${REQUEST_ID}/match/${expected}`,
    );
  });

  it("handles a blank municipality in both the detail and highlights", async () => {
    vi.stubGlobal("fetch", async () => jsonResponse(makeFixture({ municipality_name: "  " })));
    render(<RequestDetail requestId={REQUEST_ID} />);

    expect(await screen.findByText("Non disponibile")).toBeInTheDocument();
    expect(screen.getByText(/Persona assistita: Giovanni/)).toHaveTextContent(
      "Comune: Non disponibile",
    );
    expect(screen.getByRole("main")).not.toHaveTextContent(/ISTAT|037006/);
  });

  it("shows a 404 Italian state when the request does not exist", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({ detail: "Request not found" }, 404));
    vi.stubGlobal("fetch", fetchMock);

    render(<RequestDetail requestId={REQUEST_ID} />);

    expect(
      await screen.findByRole("heading", { level: 1, name: "Richiesta non trovata" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent(
      "La richiesta indicata non esiste o non è più disponibile.",
    );
    expect(screen.getByRole("link", { name: "Torna all'elenco" })).toHaveAttribute(
      "href",
      "/operatore",
    );
  });

  it("reloads the request when a colleague already confirmed the consent (409)", async () => {
    const user = userEvent.setup();
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(makeFixture({ free_text: null })))
      .mockResolvedValueOnce(
        jsonResponse({ detail: "cannot confirm consent for request in status in_review" }, 409),
      )
      .mockResolvedValueOnce(
        jsonResponse(
          makeFixture({ status: "in_review", consent_confirmed_at: "2026-12-16T09:00:00Z" }),
        ),
      );
    vi.stubGlobal("fetch", fetchMock);

    render(<RequestDetail requestId={REQUEST_ID} />);

    expect(
      await screen.findByText("Nessuna nota aggiuntiva inserita dalla famiglia."),
    ).toBeInTheDocument();

    await user.click(
      screen.getByRole("button", { name: "Confermo il consenso raccolto al telefono" }),
    );

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Nel frattempo la richiesta è cambiata");
    expect(alert).not.toHaveTextContent("cannot confirm consent");

    // The page shows the real state, not a consent button that can only fail again.
    expect(await screen.findByText("In lavorazione")).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Confermo il consenso raccolto al telefono" }),
    ).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Trova badanti" })).toBeEnabled();
  });

  it("cancels a request with a reason and a second click", async () => {
    const user = userEvent.setup();
    let sent: unknown;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (req: Request) => {
        const path = new URL(req.url).pathname;
        if (path.endsWith("/close")) {
          sent = await req.json();
          return jsonResponse({ id: REQUEST_ID, status: "cancelled" });
        }
        return jsonResponse(path.endsWith("/matches") ? [] : makeFixture());
      }),
    );
    render(<RequestDetail requestId={REQUEST_ID} />);

    const cancel = await screen.findByRole("button", { name: "Annulla la richiesta" });
    expect(cancel).toBeDisabled();
    await user.selectOptions(screen.getByLabelText("Motivo"), "La famiglia non risponde");
    await user.click(cancel);
    expect(sent).toBeUndefined();
    await user.click(screen.getByRole("button", { name: "Conferma" }));

    expect(await screen.findByText("Annullata")).toBeInTheDocument();
    expect(sent).toEqual({ reason: "family_unreachable" });
    expect(screen.queryByLabelText("Motivo")).toBeNull();
    expect(screen.getByRole("button", { name: "Trova badanti" })).toBeDisabled();
  });

  it.each(["matching", "placed", "closed", "cancelled"] as const)(
    "does not offer to close a request that is %s",
    async (status) => {
      vi.stubGlobal(
        "fetch",
        vi.fn(async (req: Request) =>
          jsonResponse(req.url.endsWith("/matches") ? [] : makeFixture({ status })),
        ),
      );
      render(<RequestDetail requestId={REQUEST_ID} />);
      expect(await screen.findByText("Punti salienti")).toBeInTheDocument();
      expect(screen.queryByLabelText("Motivo")).toBeNull();
    },
  );
});

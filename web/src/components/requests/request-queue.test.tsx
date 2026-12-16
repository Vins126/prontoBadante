// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { formatRequestAge, formatWeekdays, type CareRequestSummary } from "./labels";
import { RequestQueue } from "./request-queue";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const hoursAgo = (hours: number) => new Date(Date.now() - hours * 60 * 60 * 1000).toISOString();

const FIXTURE_ITEMS: CareRequestSummary[] = [
  {
    id: "11111111-1111-1111-1111-111111111111",
    status: "submitted",
    care_type: "live_in",
    municipality_code: "037006",
    municipality_name: "Bologna",
    created_at: hoursAgo(50),
    assigned_operator_id: null,
    prefers_phone_call: true,
  },
  {
    id: "22222222-2222-2222-2222-222222222222",
    status: "in_review",
    care_type: "day",
    municipality_code: "036023",
    municipality_name: "Modena",
    prefers_phone_call: false,
    created_at: hoursAgo(4),
    assigned_operator_id: "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
  },
];

describe("labels helpers", () => {
  it("formats request age in plain Italian and handles edge dates", () => {
    const now = new Date("2026-12-16T12:00:00Z");
    expect(formatRequestAge("2026-12-16T11:59:30Z", now)).toBe("Poco fa");
    expect(formatRequestAge("2026-12-16T11:45:00Z", now)).toBe("15 minuti fa");
    expect(formatRequestAge("2026-12-16T09:00:00Z", now)).toBe("3 ore fa");
    expect(formatRequestAge("2026-12-14T12:00:00Z", now)).toBe("2 giorni fa");
    expect(formatRequestAge("not-a-date", now)).toBe("Data non disponibile");
  });

  it("formats contiguous and non-contiguous weekdays", () => {
    expect(formatWeekdays([1, 2, 3, 4, 5, 6, 7])).toBe("Tutti i giorni (Lun–Dom)");
    expect(formatWeekdays([1, 2, 3, 4, 5])).toBe("Lun–Ven");
    expect(formatWeekdays([5, 1, 3])).toBe("Lun, Mer, Ven");
    expect(formatWeekdays([])).toBe("Giorni non indicati");
  });
});

describe("RequestQueue", () => {
  it("renders request fixtures with status badges, age, Chiamare badge and links", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const req = input instanceof Request ? input : new Request(input);
      const url = new URL(req.url);
      expect(url.pathname).toBe("/requests");
      expect(url.searchParams.get("page")).toBe("1");
      expect(url.searchParams.get("size")).toBe("25");
      expect(url.searchParams.get("status")).toBeNull();
      return jsonResponse({ items: FIXTURE_ITEMS, total: 2 });
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<RequestQueue />);

    const table = await screen.findByRole("table", {
      name: "Elenco delle richieste di assistenza",
    });
    const rows = within(table).getAllByRole("row");
    // 1 header row + 2 data rows
    expect(rows).toHaveLength(3);
    expect(within(table).getByRole("columnheader", { name: "Comune" })).toBeInTheDocument();
    expect(table).not.toHaveTextContent(/ISTAT|037006|036023/);

    expect(within(rows[1]).getByText("#11111111")).toBeInTheDocument();
    expect(within(rows[1]).getByText("Ricevuta")).toBeInTheDocument();
    expect(within(rows[1]).getByText("Convivenza")).toBeInTheDocument();
    expect(within(rows[1]).getByText("Bologna")).toBeInTheDocument();
    expect(within(rows[1]).getByText("2 giorni fa")).toBeInTheDocument();
    expect(within(rows[1]).getByText("Chiamare")).toBeInTheDocument();
    expect(within(rows[1]).getByText("Da assegnare")).toBeInTheDocument();
    expect(within(rows[1]).getByRole("link", { name: "Apri richiesta #11111111" })).toHaveAttribute(
      "href",
      "/operatore/richieste/11111111-1111-1111-1111-111111111111",
    );

    expect(within(rows[2]).getByText("#22222222")).toBeInTheDocument();
    expect(within(rows[2]).getByText("In lavorazione")).toBeInTheDocument();
    expect(within(rows[2]).getByText("Diurna")).toBeInTheDocument();
    expect(within(rows[2]).getByText("Modena")).toBeInTheDocument();
    expect(within(rows[2]).getByText("4 ore fa")).toBeInTheDocument();
    expect(within(rows[2]).getByText("Assegnata")).toBeInTheDocument();
    expect(within(rows[2]).queryByText("Chiamare")).not.toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("filters by status and paginates requests", async () => {
    const user = userEvent.setup();
    const seenCalls: Array<{ status: string | null; page: string | null }> = [];

    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const req = input instanceof Request ? input : new Request(input);
      const url = new URL(req.url);
      const status = url.searchParams.get("status");
      const page = url.searchParams.get("page");
      seenCalls.push({ status, page });

      if (status === "cancelled") {
        return jsonResponse({ items: [], total: 0 });
      }
      if (page === "2") {
        return jsonResponse({ items: [FIXTURE_ITEMS[1]], total: 3 });
      }
      return jsonResponse({ items: [FIXTURE_ITEMS[0]], total: 3 });
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<RequestQueue pageSize={2} />);

    await screen.findByText("#11111111");
    expect(screen.getByText("Pagina 1 di 2")).toBeInTheDocument();

    // Go to page 2
    await user.click(screen.getByRole("button", { name: "Successiva" }));
    await screen.findByText("#22222222");
    expect(screen.getByText("Pagina 2 di 2")).toBeInTheDocument();

    // Filtering resets page back to 1
    await user.click(screen.getByRole("button", { name: "Annullata" }));
    expect(await screen.findByText("Nessuna richiesta trovata")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Annullata" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );

    // Reset filter from empty state
    await user.click(screen.getByRole("button", { name: "Mostra tutte le richieste" }));
    await screen.findByText("#11111111");

    expect(seenCalls).toEqual([
      { status: null, page: "1" },
      { status: null, page: "2" },
      { status: "cancelled", page: "1" },
      { status: null, page: "1" },
    ]);
  });

  it("shows an Italian error alert and retries on failure", async () => {
    const user = userEvent.setup();
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse({ detail: "Internal database failure" }, 500))
      .mockResolvedValueOnce(jsonResponse({ items: [FIXTURE_ITEMS[0]], total: 1 }));
    vi.stubGlobal("fetch", fetchMock);

    render(<RequestQueue />);

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Errore interno del server");
    expect(alert).not.toHaveTextContent("Internal database failure");

    await user.click(screen.getByRole("button", { name: "Riprova" }));
    await waitFor(() => {
      expect(screen.getByText("#11111111")).toBeInTheDocument();
    });
  });
});

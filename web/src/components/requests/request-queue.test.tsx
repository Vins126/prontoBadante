// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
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
    requester_name: "Gloria Volta",
    care_recipient_first_name: "Giancarlo",
    start_date: "2027-01-17",
    family_accepted: false,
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
    requester_name: "Rita Fabbri",
    care_recipient_first_name: "Anna",
    start_date: "2027-01-10",
    family_accepted: false,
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

const COUNTS = { to_call: 12, to_match: 5, to_choose: 3, waiting_family: 6, closed: 4 };

/** Answers GET /requests and records the query of every call. */
function stubQueue(
  answer: (query: URLSearchParams) => { items: CareRequestSummary[]; total: number },
) {
  const queries: Record<string, string>[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = new URL((input instanceof Request ? input : new Request(input)).url);
      expect(url.pathname).toBe("/requests");
      queries.push(Object.fromEntries(url.searchParams));
      return jsonResponse({ ...answer(url.searchParams), counts: COUNTS });
    }),
  );
  return queries;
}

describe("RequestQueue", () => {
  it("opens on who to call, with counts, names and the next action", async () => {
    const queries = stubQueue(() => ({ items: FIXTURE_ITEMS, total: 2 }));
    const { container } = render(<RequestQueue />);

    const list = await screen.findByRole("list", { name: /Elenco delle richieste/ });
    expect(queries).toEqual([{ group: "to_call", page: "1", size: "25" }]);
    expect(screen.getByRole("button", { name: "12 Da chiamare" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    for (const name of [
      "5 Pronte per la ricerca",
      "3 Badante da scegliere",
      "6 In attesa della famiglia",
      "4 Concluse",
    ]) {
      expect(screen.getByRole("button", { name })).toHaveAttribute("aria-pressed", "false");
    }

    const [gloria, rita] = within(list).getAllByRole("listitem");
    expect(gloria).toHaveTextContent("Gloria Volta");
    expect(gloria).toHaveTextContent("per Giancarlo");
    expect(gloria).toHaveTextContent("Convivenza, Bologna");
    expect(gloria).toHaveTextContent("dal 17 gennaio 2027");
    expect(gloria).toHaveTextContent("2 giorni fa");
    expect(gloria).toHaveTextContent("Vuole una telefonata");
    expect(gloria).not.toHaveTextContent("Assegnata");
    expect(
      within(gloria).getByRole("link", { name: "Chiama la famiglia: Gloria Volta" }),
    ).toHaveAttribute("href", "/operatore/richieste/11111111-1111-1111-1111-111111111111");
    expect(rita).toHaveTextContent("Diurna, Modena");
    expect(rita).toHaveTextContent("Assegnata a un collega");
    expect(rita).not.toHaveTextContent("Vuole una telefonata");
    expect(within(rita).getByRole("link", { name: /^Cerca le badanti/ })).toBeInTheDocument();
    expect(list).not.toHaveTextContent(/037006|#1111/);

    const { violations } = await axe.run(container, {
      rules: { "color-contrast": { enabled: false }, region: { enabled: false } },
    });
    expect(violations.map((v) => v.id)).toEqual([]);
  });

  it("shows only the ones given to me", async () => {
    const user = userEvent.setup();
    const queries = stubQueue((query) =>
      query.get("mine") ? { items: [], total: 0 } : { items: FIXTURE_ITEMS, total: 2 },
    );
    render(<RequestQueue />);
    await screen.findByRole("list", { name: /Elenco delle richieste/ });
    await user.click(screen.getByRole("checkbox", { name: "Solo le mie" }));
    expect(
      await screen.findByText("Nessuna richiesta affidata a te in questo gruppo."),
    ).toBeInTheDocument();
    expect(queries.at(-1)).toEqual({ group: "to_call", mine: "true", page: "1", size: "25" });
  });

  it("puts forward a yes given from the family's page", async () => {
    const item = { ...FIXTURE_ITEMS[1], status: "outcome_sent" as const, family_accepted: true };
    stubQueue(() => ({ items: [item], total: 1 }));
    render(<RequestQueue />);
    expect(await screen.findByText("La famiglia ha accettato")).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Conferma la risposta: Rita Fabbri" }),
    ).toBeInTheDocument();
  });

  it("changes group and page", async () => {
    const user = userEvent.setup();
    const queries = stubQueue((query) =>
      query.get("group") === "closed"
        ? { items: [], total: 0 }
        : { items: [FIXTURE_ITEMS[query.get("page") === "2" ? 1 : 0]], total: 3 },
    );
    render(<RequestQueue pageSize={2} />);

    await screen.findByText("Gloria Volta");
    expect(screen.getByText(/Pagina 1 di 2/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Successiva" }));
    await screen.findByText("Rita Fabbri");
    expect(screen.getByRole("button", { name: "Successiva" })).toBeDisabled();

    await user.click(screen.getByRole("button", { name: /Concluse/ }));
    expect(await screen.findByText("Nessuna richiesta in questo gruppo.")).toBeInTheDocument();
    expect(queries.map(({ group, page }) => [group, page])).toEqual([
      ["to_call", "1"],
      ["to_call", "2"],
      ["closed", "1"],
    ]);
  });

  it("searches in every group, shows the status and goes back", async () => {
    const user = userEvent.setup();
    const queries = stubQueue(() => ({ items: [FIXTURE_ITEMS[1]], total: 1 }));
    render(<RequestQueue />);
    await screen.findByText("Rita Fabbri");
    expect(screen.queryByText("In lavorazione")).not.toBeInTheDocument();

    const field = screen.getByRole("searchbox", { name: "Cerca per nome o comune" });
    await user.type(field, "rita@example.org{Enter}");
    expect(screen.getByRole("alert")).toHaveTextContent("Scrivi solo un nome o un comune");
    expect(queries).toHaveLength(1);

    await user.clear(field);
    await user.type(field, " Rita {Enter}");
    expect(await screen.findByText("In lavorazione")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Risultati per «Rita»" })).toBeInTheDocument();
    expect(queries.at(-1)).toEqual({ q: "Rita", page: "1", size: "25" });
    expect(JSON.stringify({ ...window.sessionStorage })).not.toContain("Rita");

    await user.click(screen.getByRole("button", { name: /Badante da scegliere/ }));
    await screen.findByText("Rita Fabbri");
    expect(queries.at(-1)).toMatchObject({ q: "Rita", group: "to_choose" });

    await user.click(screen.getByRole("button", { name: "Togli la ricerca" }));
    await screen.findByText("Rita Fabbri");
    expect(field).toHaveValue("");
    expect(queries.at(-1)).toEqual({ group: "to_call", page: "1", size: "25" });
  });

  it("shows an Italian error alert and retries on failure", async () => {
    const user = userEvent.setup();
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse({ detail: "Internal database failure" }, 500))
      .mockResolvedValueOnce(jsonResponse({ items: [FIXTURE_ITEMS[0]], total: 1, counts: COUNTS }));
    vi.stubGlobal("fetch", fetchMock);

    render(<RequestQueue />);

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Errore interno del server");
    expect(alert).not.toHaveTextContent("Internal database failure");

    await user.click(screen.getByRole("button", { name: "Riprova" }));
    expect(await screen.findByText("Gloria Volta")).toBeInTheDocument();
  });
});

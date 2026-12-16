// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { Activity } from "react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";

import { CaregiverList } from "./caregiver-list";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const item = {
  id: "11111111-1111-1111-1111-111111111111",
  first_name: "Anna",
  last_name: "D’Elia",
  status: "candidate",
  municipality_code: "037006",
  municipality_name: "Bologna",
  created_at: "2026-12-01T10:00:00Z",
};

it("shows each municipality name and never falls back to an ISTAT code", async () => {
  const items = [
    item,
    { ...item, id: "2", municipality_code: "036023", municipality_name: "Modena" },
    { ...item, id: "3", municipality_name: "  " },
    { ...item, id: "4", municipality_name: undefined },
  ];
  vi.stubGlobal("fetch", async () => Response.json({ items, total: items.length }));
  render(<CaregiverList />);
  const list = await screen.findByRole("list", { name: "Elenco badanti" });
  expect(screen.getByText("Bologna")).toBeVisible();
  expect(screen.getByText("Modena")).toBeVisible();
  expect(screen.getAllByText("Non disponibile")).toHaveLength(2);
  expect(list).not.toHaveTextContent(/ISTAT|037006|036023/);
});

it("keeps the submitted search, filter and page when Next restores the list after a profile", async () => {
  const user = userEvent.setup();
  const urls: URL[] = [];
  vi.stubGlobal("fetch", async (req: Request) => {
    urls.push(new URL(req.url));
    return Response.json({ items: [item], total: 26 });
  });
  const list = (visible: boolean) => (
    <Activity mode={visible ? "visible" : "hidden"}>
      <CaregiverList />
    </Activity>
  );
  const view = render(list(true));
  const link = await screen.findByRole("link", { name: /Anna D’Elia/ });
  expect(link).toHaveAttribute("href", "/operatore/badanti/" + item.id);
  expect(urls[0].pathname).toBe("/caregivers");
  expect(urls[0].searchParams.has("status")).toBe(false);
  await user.click(screen.getByRole("button", { name: "Candidata" }));
  const input = screen.getByRole("searchbox", { name: "Nome o cognome" });
  await user.type(input, " D’Elia {Enter}");
  await user.click(await screen.findByRole("button", { name: "Successiva" }));
  expect(await screen.findByText(/Pagina 2 di 2/)).toBeVisible();
  expect(screen.getByRole("button", { name: "Successiva" })).toBeDisabled();
  const before = urls.length;
  view.rerender(list(false));
  view.rerender(list(true));
  await waitFor(() => expect(urls).toHaveLength(before + 1));
  expect(Object.fromEntries(urls.at(-1)!.searchParams)).toEqual({
    status: "candidate",
    q: "D’Elia",
    page: "2",
    size: "25",
  });
  expect(input).toHaveValue(" D’Elia ");
  expect(screen.getByRole("button", { name: "Candidata" })).toHaveAttribute("aria-pressed", "true");
  await user.click(await screen.findByRole("button", { name: "Precedente" }));
  expect(await screen.findByText(/Pagina 1 di 2/)).toBeVisible();
  await user.clear(input);
  await user.keyboard("{Enter}");
  expect(urls.at(-1)!.searchParams.has("q")).toBe(false);
  expect(window.location.search).toBe("");
});

it("ignores stale responses and lets staff return from a page emptied by another review", async () => {
  const user = userEvent.setup();
  const late = Promise.withResolvers<Response>();
  const fetcher = vi
    .fn()
    .mockReturnValueOnce(late.promise)
    .mockResolvedValueOnce(Response.json({ items: [item], total: 26 }))
    .mockResolvedValueOnce(Response.json({ items: [], total: 25 }))
    .mockResolvedValueOnce(Response.json({ items: [item], total: 25 }));
  vi.stubGlobal("fetch", fetcher);
  render(<CaregiverList />);
  await user.click(screen.getByRole("button", { name: "Candidata" }));
  await screen.findByText(/Pagina 1 di 2/);
  late.resolve(Response.json({ items: [], total: 0 }));
  await user.click(screen.getByRole("button", { name: "Successiva" }));
  expect(await screen.findByText(/Non ci sono più profili/)).toBeVisible();
  expect(screen.queryByText(/Pagina 2 di 1/)).toBeNull();
  await user.click(screen.getByRole("button", { name: "Precedente" }));
  expect(await screen.findByText(/Pagina 1 di 1/)).toBeVisible();
});

it("shows loading, an Italian error and an empty result after keyboard retry", async () => {
  const user = userEvent.setup();
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockResolvedValueOnce(Response.json({ detail: "private" }, { status: 503 }))
      .mockResolvedValueOnce(Response.json({ items: [], total: 0 })),
  );
  render(<CaregiverList />);
  expect(screen.getByRole("status")).toHaveTextContent("Caricamento");
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Servizio temporaneamente non disponibile",
  );
  screen.getByRole("button", { name: "Riprova" }).focus();
  await user.keyboard("{Enter}");
  expect(await screen.findByText("Nessuna badante trovata.")).toBeVisible();
});

it("does not put email, phone, NUL or overlong input into requests or error messages", async () => {
  const fetcher = vi.fn(async () => Response.json({ items: [], total: 0 }));
  vi.stubGlobal("fetch", fetcher);
  render(<CaregiverList />);
  await screen.findByText("Nessuna badante trovata.");
  for (const value of ["anna@example.org", "+39 000 111111", "Anna\0R", "x".repeat(81)]) {
    fireEvent.change(screen.getByRole("searchbox"), { target: { value } });
    fireEvent.submit(screen.getByRole("search"));
    expect(screen.getByRole("alert")).toHaveTextContent("Inserisci solo un nome");
    expect(screen.getByRole("alert")).not.toHaveTextContent(value);
  }
  expect(fetcher).toHaveBeenCalledTimes(1);
});

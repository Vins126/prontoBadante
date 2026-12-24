// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, expect, it, vi } from "vitest";

import { AuditTrail } from "./audit-trail";
import { Users } from "./users";

const ME = "11111111-1111-1111-1111-111111111111";
const ADA = "22222222-2222-2222-2222-222222222222";
const REQUEST = "33333333-3333-3333-3333-333333333333";

vi.mock("@/components/staff/staff-shell", () => ({ useStaffUser: () => ({ id: ME }) }));

const account = (id: string, full_name: string, extra = {}) => ({
  id,
  full_name,
  email: `${full_name.toLowerCase()}@example.org`,
  role: "operator",
  is_active: true,
  totp_enabled: true,
  ...extra,
});
const USERS = [account(ME, "Io", { role: "admin" }), account(ADA, "Ada")];

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("disables another account after a confirmation, never the own one", async () => {
  const user = userEvent.setup();
  const calls: [string, string, unknown][] = [];
  const answers = [
    Response.json({ detail: "x" }, { status: 503 }),
    Response.json(account(ADA, "Ada", { is_active: false })),
  ];
  vi.stubGlobal("fetch", async (request: Request) => {
    if (request.method === "GET") return Response.json(USERS);
    calls.push([request.method, new URL(request.url).pathname, await request.json()]);
    return answers.shift();
  });
  const { container } = render(<Users />);
  const [mine, hers] = within(await screen.findByRole("list", { name: "Account" })).getAllByRole(
    "listitem",
  );
  expect(within(mine).queryByRole("button")).toBeNull();
  await user.click(within(hers).getByRole("button", { name: "Disattiva: Ada" }));
  expect(calls).toEqual([]);
  expect((await axe.run(container)).violations).toEqual([]);
  await user.click(within(hers).getByRole("button", { name: "Conferma" }));
  expect(await within(hers).findByRole("alert")).toBeInTheDocument();
  await user.click(within(hers).getByRole("button", { name: "Conferma" }));
  expect(await screen.findByText("Account di Ada disattivato.")).toBeInTheDocument();
  expect(calls[1]).toEqual(["PUT", `/admin/users/${ADA}/active`, { is_active: false }]);
  expect(within(hers).getByText("Disattivato")).toBeInTheDocument();
  expect(within(hers).getAllByRole("button")).toHaveLength(1); // "Riattiva"
});

it("creates an account and shows it", async () => {
  const user = userEvent.setup();
  vi.stubGlobal("fetch", async (request: Request) =>
    request.method === "GET"
      ? Response.json(USERS)
      : Response.json(account("4", "Bea", { totp_enabled: false }), { status: 201 }),
  );
  render(<Users />);
  await user.type(await screen.findByLabelText("Nome e cognome"), "Bea");
  await user.type(screen.getByLabelText("Email"), "bea@example.org");
  await user.type(screen.getByLabelText(/Prima password/), "una-password-lunga");
  await user.click(screen.getByRole("button", { name: "Crea l'account" }));
  expect(await screen.findByText("Account di Bea creato.")).toBeInTheDocument();
  expect(screen.getByText("Secondo codice da attivare")).toBeInTheDocument();
  expect(screen.getByLabelText(/Prima password/)).toHaveValue("");
});

it("filters the log and goes back to the first page", async () => {
  const user = userEvent.setup();
  const asked: URLSearchParams[] = [];
  vi.stubGlobal("fetch", async (request: Request) => {
    const url = new URL(request.url);
    if (url.pathname === "/admin/users") return Response.json(USERS);
    asked.push(url.searchParams);
    return Response.json({
      total: 60,
      items: [
        {
          id: 1,
          at: "2026-12-22T10:00:00Z",
          actor_user_id: ADA,
          actor_name: "Ada",
          actor_kind: "user",
          action: "request.viewed",
          entity_type: "care_request",
          entity_id: REQUEST,
        },
      ],
    });
  });
  const { container } = render(<AuditTrail about={REQUEST} />);
  expect(await screen.findByRole("link", { name: "Richiesta" })).toHaveAttribute(
    "href",
    `/operatore/richieste/${REQUEST}`,
  );
  expect(within(screen.getByRole("table")).getByText("Ha aperto una richiesta")).toBeVisible();
  expect((await axe.run(container)).violations).toEqual([]);
  await user.click(screen.getByRole("button", { name: "Successiva" }));
  await screen.findByText(/Pagina 2 di 2/);
  await user.selectOptions(screen.getByLabelText("Persona"), "Ada");
  await user.selectOptions(screen.getByLabelText("Azione"), "Ha aperto una richiesta");
  fireEvent.change(screen.getByLabelText("Dal"), { target: { value: "2026-12-01" } });
  await waitFor(() =>
    expect(Object.fromEntries(asked.at(-1)!)).toEqual({
      page: "1",
      size: "50",
      entity_id: REQUEST,
      actor_id: ADA,
      action: "request.viewed",
      from_day: "2026-12-01",
    }),
  );
  await user.click(await screen.findByRole("button", { name: "Togli i filtri" }));
  await waitFor(() => expect(asked.at(-1)!.has("actor_id")).toBe(false));
});

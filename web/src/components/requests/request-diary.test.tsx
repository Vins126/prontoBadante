// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, expect, it, vi } from "vitest";

import { RequestDiary, diaryText } from "./request-diary";

vi.mock("@/components/staff/staff-shell", () => ({
  useStaffUser: () => ({ id: "op-1", role: "operator" }),
}));

afterEach(() => {
  cleanup();
  sessionStorage.clear();
  vi.unstubAllGlobals();
});

const entry = {
  at: "2026-12-20T10:00:00Z",
  actor_kind: "user",
  actor_name: "Olga Operatrice",
  value: null,
  person: null,
  note_id: null,
  author_id: null,
  text: null,
};
const NOTES = [
  { ...entry, action: "request.note_added", note_id: "n-1", author_id: "op-1", text: "Mia nota" },
  { ...entry, action: "request.note_added", note_id: "n-2", author_id: "op-2", text: "Di Paolo" },
];

function stub(failWith?: number) {
  const calls: { method: string; path: string; body: unknown }[] = [];
  vi.stubGlobal("fetch", async (input: Request) => {
    const path = new URL(input.url).pathname;
    if (input.method === "GET") {
      return Response.json({
        assigned_operator_id: "op-1",
        operators: [
          { id: "op-1", full_name: "Olga Operatrice" },
          { id: "op-2", full_name: "Paolo Collega" },
        ],
        entries: [
          { ...entry, action: "request.submitted", actor_kind: "family", actor_name: null },
          { ...entry, action: "match.sent", value: "phone", person: "Elena Popa" },
          { ...entry, action: "something.new" },
          ...NOTES,
        ],
      });
    }
    const text = await input.text();
    calls.push({ method: input.method, path, body: text ? JSON.parse(text) : null });
    return failWith
      ? Response.json(
          { detail: "the new operator has no active staff account" },
          { status: failWith },
        )
      : new Response(null, { status: 204 });
  });
  return calls;
}

it("tells the story in Italian and leaves out what it does not know", async () => {
  stub();
  const { container } = render(<RequestDiary requestId="r-1" refreshKey="placed" />);
  const items = within(await screen.findByRole("list")).getAllByRole("listitem");
  expect(items).toHaveLength(4);
  expect(items[0]).toHaveTextContent(/Richiesta arrivata.*Famiglia/);
  expect(items[1]).toHaveTextContent("Proposta alla famiglia (telefono): Elena Popa");
  expect(container).not.toHaveTextContent("something.new");
  const { violations } = await axe.run(container, {
    rules: { "color-contrast": { enabled: false }, region: { enabled: false } },
  });
  expect(violations.map((v) => v.id)).toEqual([]);
});

it("saves a note, and lets only its author delete it after a confirmation", async () => {
  const calls = stub();
  const user = userEvent.setup();
  render(<RequestDiary requestId="r-1" refreshKey="placed" />);
  await user.type(await screen.findByLabelText("Nuova nota"), " Richiamare lunedì ");
  await user.click(screen.getByRole("button", { name: "Salva la nota" }));
  await waitFor(() => expect(screen.getByLabelText("Nuova nota")).toHaveValue(""));
  expect(calls).toEqual([
    { method: "POST", path: "/requests/r-1/notes", body: { text: "Richiamare lunedì" } },
  ]);

  await user.click(screen.getByRole("button", { name: "Cancella la nota" }));
  expect(calls).toHaveLength(1);
  await user.click(screen.getByRole("button", { name: "Conferma: cancella la nota" }));
  await waitFor(() => expect(calls[1]?.path).toBe("/requests/r-1/notes/n-1"));
});

it("gives the request to a colleague, and says why it cannot", async () => {
  const calls = stub(409);
  const user = userEvent.setup();
  render(<RequestDiary requestId="r-1" refreshKey="placed" />);
  const select = await screen.findByLabelText("Chi segue la richiesta");
  expect(select).toHaveDisplayValue("Olga Operatrice (tu)");
  expect(screen.getByRole("button", { name: "Affida" })).toBeDisabled();
  await user.selectOptions(select, "Paolo Collega");
  await user.click(screen.getByRole("button", { name: "Affida" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("non è più attivo");
  expect(calls[0]).toEqual({
    method: "PUT",
    path: "/requests/r-1/operator",
    body: { operator_id: "op-2" },
  });
});

it.each([
  ["request.closed", "duplicate", "Richiesta chiusa: Richiesta doppia"],
  ["request.closed", null, "Richiesta chiusa"],
  ["match.caregiver_answered", "yes", "Ha detto sì: la badante"],
  ["match.outcome_recorded", "declined", "La famiglia non ha accettato"],
  ["match.follow_up_recorded", "ended", "Come va: Rapporto concluso"],
])("%s with %s", (action, value, text) => {
  expect(diaryText({ ...entry, action, value })).toBe(text);
});

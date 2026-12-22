// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, expect, it, vi } from "vitest";

import { ProposalReply } from "./proposal-reply";

const PROPOSAL = {
  caregiver_first_name: "Ana",
  availabilities: [
    {
      type: "day",
      schedule: { weekdays: [1, 2], start_time: "09:00:00", end_time: "13:00:00" },
      period: { start: "2027-01-10", end: null },
    },
  ],
  operator_note: "Colloquio in sede.",
  accepted_at: null as string | null,
};
const REQUEST = {
  id: "11111111-1111-1111-1111-111111111111",
  status: "proposed",
  status_label_it: "Proposte pronte",
  updated_at: "2026-12-16T10:00:00Z",
};

/** A small API: the proposal opens with the code 123456 and takes one answer. */
function stubApi({ verified = false, conflict = false } = {}) {
  const calls: string[] = [];
  let open = verified;
  let acceptedAt: string | null = null;
  vi.stubGlobal("fetch", async (request: Request) => {
    const key = `${request.method} ${new URL(request.url).pathname.replace("/family", "")}`;
    calls.push(key);
    if (key === "GET /request/proposal") {
      return open
        ? Response.json({ ...PROPOSAL, accepted_at: acceptedAt })
        : Response.json({ detail: "One-time code required" }, { status: 403 });
    }
    if (key === "POST /otp") return new Response(null, { status: 202 });
    const body = (await request.json()) as { code?: string; answer?: string };
    if (key === "POST /otp/verify") {
      open = body.code === "123456";
      return open
        ? new Response(null, { status: 204 })
        : Response.json({ detail: "Invalid or expired OTP code" }, { status: 401 });
    }
    if (conflict) {
      return Response.json({ detail: "the proposal is no longer open" }, { status: 409 });
    }
    if (body.answer === "accepted") acceptedAt = "2026-12-16T12:00:00Z";
    return Response.json(REQUEST);
  });
  return calls;
}

function show() {
  const onAnswered = vi.fn();
  const onReload = vi.fn();
  const { container } = render(<ProposalReply onAnswered={onAnswered} onReload={onReload} />);
  return { onAnswered, onReload, container, user: userEvent.setup() };
}

async function expectAccessible(container: Element) {
  const { violations } = await axe.run(container, {
    rules: { "color-contrast": { enabled: false }, region: { enabled: false } },
  });
  expect(violations.map((v) => v.id)).toEqual([]);
}

const press = (name: string) => screen.findByRole("button", { name });

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows the proposal only after the code, then takes a yes in two steps", async () => {
  const calls = stubApi();
  const { user, container, onAnswered } = show();
  expect(calls).toEqual([]);
  await user.click(await press("Leggi e rispondi"));
  const code = await screen.findByLabelText("Codice");
  expect(container).not.toHaveTextContent("Ana");
  await expectAccessible(container);

  await user.type(code, "12");
  await user.click(await press("Continua"));
  expect(screen.getByRole("alert")).toHaveTextContent("Il codice ha 6 numeri.");
  await user.clear(code);
  await user.type(code, "999 999");
  await user.click(await press("Continua"));
  expect(await screen.findByRole("alert")).toHaveTextContent("Codice sbagliato o scaduto");
  await user.click(await press("Mandami un altro codice"));
  expect(await screen.findByRole("status")).toHaveTextContent("nuovo codice");
  await user.type(code, "123456");
  await user.click(await press("Continua"));

  expect(await screen.findByRole("heading", { name: "Ti proponiamo Ana" })).toHaveFocus();
  expect(container).toHaveTextContent("09:00 – 13:00");
  expect(container).toHaveTextContent("Colloquio in sede.");
  await expectAccessible(container);
  await user.click(await press("Accetto"));
  expect(calls.at(-1)).toBe("GET /request/proposal");
  await user.click(await press("Sì, accetto"));
  await waitFor(() => expect(container).toHaveTextContent("Hai accettato Ana"));
  expect(screen.queryByRole("button")).toBeNull();
  expect(onAnswered).not.toHaveBeenCalled();
});

it("does not ask for a second code and hands back the request after a no", async () => {
  const calls = stubApi({ verified: true });
  const { user, onAnswered } = show();
  await user.click(await press("Leggi e rispondi"));
  await user.click(await press("Vorrei un'altra proposta"));
  await user.click(await press("Torna indietro"));
  await user.click(await press("Vorrei un'altra proposta"));
  await user.click(await press("Sì, voglio un'altra proposta"));
  await waitFor(() => expect(onAnswered).toHaveBeenCalledWith(REQUEST));
  expect(calls).toEqual(["GET /request/proposal", "POST /request/proposal/answer"]);
});

it("reloads the page when somebody already answered on the phone", async () => {
  stubApi({ verified: true, conflict: true });
  const { user, onReload } = show();
  await user.click(await press("Leggi e rispondi"));
  await user.click(await press("Accetto"));
  await user.click(await press("Sì, accetto"));
  await waitFor(() => expect(onReload).toHaveBeenCalled());
});

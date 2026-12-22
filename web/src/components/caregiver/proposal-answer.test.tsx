// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { components } from "@/lib/api/client";

import { ProposalAnswer } from "./proposal-answer";

const PROPOSAL: components["schemas"]["CaregiverAskOut"] = {
  care_type: "night",
  weekdays: [1, 3, 5],
  start_time: "21:00:00",
  end_time: "07:00:00",
  start_date: "2027-01-15",
  end_date: null,
  municipality_name: "Modena",
  distance_km: 0,
  skills: ["mobility", "supervision"],
  needs_driver: false,
  private_room_available: null,
};

function json(body: unknown, status = 200): Response {
  return new Response(status === 204 ? null : JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

/** Answers `/proposal/view` and `/proposal/answer`; keeps what was sent. */
function stub(view: () => Response, answer: () => Response = () => json(null, 204)) {
  const sent: { url: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      sent.push({ url: request.url, body: await request.json() });
      return request.url.endsWith("/view") ? view() : answer();
    }),
  );
  return sent;
}

beforeEach(() => window.history.replaceState(null, "", "/proposta#tok.en"));
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("ProposalAnswer", () => {
  it("shows the work in plain words and sends a yes, with the token out of the address", async () => {
    const sent = stub(() => json(PROPOSAL));
    const user = userEvent.setup();
    render(<ProposalAnswer />);
    expect(await screen.findByText("Di notte")).toBeInTheDocument();
    expect(screen.getByText("Lunedì, Mercoledì, Venerdì")).toBeInTheDocument();
    expect(screen.getByText("Dalle 21:00 alle 07:00 del giorno dopo: 10 ore.")).toBeInTheDocument();
    expect(screen.getByText("Dal 15 gennaio 2027, senza una data di fine")).toBeInTheDocument();
    expect(screen.getByText("Modena, a circa 1 km da te")).toBeInTheDocument();
    expect(screen.queryByText("Stanza")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Sì, sono disponibile" }));
    expect(await screen.findByRole("heading", { name: /registrato il tuo sì/ })).toHaveFocus();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(sent.at(-1)!.body).toEqual({ token: "tok.en", available: true });
    expect(sent.every((call) => !call.url.includes("tok.en"))).toBe(true);
  });

  it("sends a no, and warns about the room when it is missing", async () => {
    const sent = stub(() =>
      json({
        ...PROPOSAL,
        care_type: "live_in",
        weekdays: [1, 2, 3, 4, 5, 6, 7],
        start_time: null,
        end_time: null,
        private_room_available: false,
      }),
    );
    const user = userEvent.setup();
    render(<ProposalAnswer />);
    expect(await screen.findByText("Non c'è una stanza solo per te")).toBeInTheDocument();
    expect(screen.getByText("Tutti i giorni")).toBeInTheDocument();
    expect(screen.queryByText("Orario")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "No, non posso" }));
    expect(await screen.findByText(/resti nel nostro elenco/)).toBeInTheDocument();
    expect(sent.at(-1)!.body).toEqual({ token: "tok.en", available: false });
  });

  it.each([
    [401, /non è valido o è scaduto/],
    [409, /non è più aperta/],
  ])("explains a link that no longer works (%i)", async (status, message) => {
    stub(() => json({ detail: "no" }, status));
    render(<ProposalAnswer />);
    expect(await screen.findByRole("alert")).toHaveTextContent(message);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("explains an answer that arrives too late", async () => {
    stub(
      () => json(PROPOSAL),
      () => json({ detail: "no" }, 409),
    );
    const user = userEvent.setup();
    render(<ProposalAnswer />);
    await user.click(await screen.findByRole("button", { name: "Sì, sono disponibile" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/non è più aperta/);
  });

  it("can try again after a server error, and asks nothing without a token", async () => {
    let calls = 0;
    const sent = stub(() => (++calls === 1 ? json({ detail: "x" }, 500) : json(PROPOSAL)));
    const user = userEvent.setup();
    render(<ProposalAnswer />);
    await user.click(await screen.findByRole("button", { name: "Riprova" }));
    expect(await screen.findByText("Di notte")).toBeInTheDocument();

    cleanup();
    window.history.replaceState(null, "", "/proposta");
    render(<ProposalAnswer />);
    expect(await screen.findByRole("alert")).toHaveTextContent(/non è valido/);
    expect(sent).toHaveLength(2);
  });
});

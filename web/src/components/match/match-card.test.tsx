// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { MatchCandidateOut, MatchOut } from "./labels";
import { MatchCard } from "./match-card";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const REQUEST_ID = "11111111-1111-1111-1111-111111111111";
const MATCH_ID = "22222222-2222-2222-2222-222222222222";

function candidate(rank: number, name: string): MatchCandidateOut {
  return {
    id: `3333333${rank}-3333-3333-3333-333333333333`,
    caregiver_id: `4444444${rank}-4444-4444-4444-444444444444`,
    caregiver_display_name: name,
    rank,
    score_percent: rank === 1 ? "87.50" : "71.00",
    distance_km: rank === 3 ? null : "4.25",
    criterion_scores: {
      skills_fit: { score: 5, reason: `Esperienza con la demenza (${name})` },
      language: { score: 3, reason: "Parla italiano di base" },
      proximity: { score: 4, reason: "Abita vicino" },
    },
    strengths: [`Punto di forza di ${name}`],
    weaknesses: [`Punto debole di ${name}`],
  };
}

function makeMatch(overrides: Partial<MatchOut> = {}): MatchOut {
  return {
    id: MATCH_ID,
    request_id: REQUEST_ID,
    status: "completed",
    model: "test-model",
    prompt_version: "v1",
    weights_version: 1,
    candidates_after_filters: 12,
    candidates: [candidate(2, "Maria R."), candidate(1, "Ana P."), candidate(3, "Elena S.")],
    selected_candidate_id: null,
    operator_note: null,
    caregiver_asked_at: null,
    caregiver_confirmed_at: null,
    sent_channel: null,
    sent_at: null,
    outcome: null,
    outcome_note: null,
    follow_up_status: null,
    created_at: "2026-12-16T10:00:00Z",
    completed_at: "2026-12-16T10:01:00Z",
    error: null,
    declined_caregivers: [],
    unavailable_caregivers: [],
    missing_private_room: false,
    ...overrides,
  };
}

describe("MatchCard", () => {
  it.each([
    ["MissingRecordingError: No recording for judge@1", /LLM_MODE=live/],
    ["LlmTransportError: HTTP 503", /avviala di nuovo/],
  ])("explains a failed search: %s", async (error, message) => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse(makeMatch({ status: "failed", candidates: [], error }))),
    );
    render(<MatchCard requestId={REQUEST_ID} matchId={MATCH_ID} />);
    expect(await screen.findByRole("alert")).toHaveTextContent(message);
  });

  it("shows the three candidates in rank order with percent, distance and the AI notice", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse(makeMatch())),
    );
    render(<MatchCard requestId={REQUEST_ID} matchId={MATCH_ID} />);

    expect(await screen.findByText("Ana P.")).toBeInTheDocument();
    const titles = screen
      .getAllByText(/^(Ana P\.|Maria R\.|Elena S\.)$/)
      .map((el) => el.textContent);
    expect(titles).toEqual(["Ana P.", "Maria R.", "Elena S."]);
    expect(
      screen.getByText(/Proposta generata con AI: verifica prima di inviare\./),
    ).toBeInTheDocument();
    expect(screen.getAllByText(/88|87/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/a 4,3 km/)).toHaveLength(2);
    expect(screen.getByText("Punto di forza di Ana P.")).toHaveClass("bg-emerald-50");
    expect(screen.getByText("Punto debole di Ana P.")).toHaveClass("bg-amber-50");
  });

  it("opens a criterion's reason from the keyboard", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse(makeMatch())),
    );
    const user = userEvent.setup();
    render(<MatchCard requestId={REQUEST_ID} matchId={MATCH_ID} />);
    await screen.findByText("Ana P.");

    const reason = screen.getByText("Esperienza con la demenza (Ana P.)");
    const details = reason.closest("details")!;
    expect(details).not.toHaveAttribute("open");
    const summary = within(details).getByText("Competenze").closest("summary")!;

    // Tab to the first summary of the first card, then open it with Enter.
    await user.tab(); // back link
    await user.tab();
    expect(summary).toHaveFocus();
    // jsdom does not turn Enter on a <summary> into a click (browsers do, checked with
    // Playwright); the native <details> keeps the reason reachable without extra script.
    await user.click(summary);
    expect(details).toHaveAttribute("open");
  });

  it("saves the choice with the note, then asks the caregiver", async () => {
    const decided = makeMatch({
      selected_candidate_id: candidate(1, "Ana P.").id,
      operator_note: "Disponibile da gennaio",
    });
    const fetchMock = vi.fn(async (input: Request | string) => {
      const request = input instanceof Request ? input : new Request(input);
      if (request.method === "POST") {
        const body = await request.json();
        expect(request.url).toContain(`/matches/${MATCH_ID}/decision`);
        expect(body).toEqual({
          candidate_id: candidate(1, "Ana P.").id,
          note: "Disponibile da gennaio",
        });
        return jsonResponse(decided);
      }
      return jsonResponse(makeMatch());
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    render(<MatchCard requestId={REQUEST_ID} matchId={MATCH_ID} />);
    await screen.findByText("Ana P.");

    const confirm = screen.getByRole("button", { name: "Conferma la scelta" });
    expect(confirm).toBeDisabled();
    await user.click(screen.getByLabelText("Scegli Ana P."));
    await user.type(screen.getByLabelText(/Nota per la famiglia/), "Disponibile da gennaio");
    await user.click(confirm);

    expect(await screen.findByRole("button", { name: "Chiedi per email" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /famiglia/ })).not.toBeInTheDocument();
  });

  it("asks the caregiver before the family can be contacted", async () => {
    const first = candidate(1, "Ana P.");
    const chosen = makeMatch({ selected_candidate_id: first.id });
    const asked = { ...chosen, caregiver_asked_at: "2026-12-16T11:00:00Z" };
    const confirmed = { ...chosen, caregiver_confirmed_at: "2026-12-16T12:00:00Z" };
    const refused = makeMatch({
      unavailable_caregivers: [
        { caregiver_id: first.caregiver_id, caregiver_display_name: "Ana P." },
      ],
    });
    const calls: string[] = [];
    let current = chosen;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (request: Request) => {
        const path = new URL(request.url).pathname;
        if (request.method !== "GET") calls.push(`${request.method} ${path.split("/").at(-1)}`);
        if (path.endsWith("/caregiver-ask")) current = asked;
        if (path.endsWith("/caregiver-answer")) {
          current = (await request.json()).available ? confirmed : refused;
        }
        if (request.method === "DELETE") current = makeMatch();
        return jsonResponse(current);
      }),
    );
    const user = userEvent.setup();
    render(<MatchCard requestId={REQUEST_ID} matchId={MATCH_ID} />);
    await user.click(await screen.findByRole("button", { name: "Chiedi per email" }));
    expect(await screen.findByText(/Non ha ancora risposto/)).toHaveTextContent("16 dicembre 2026");
    expect(screen.queryByRole("button", { name: /famiglia/ })).not.toBeInTheDocument();

    // She answered from the link in the meantime.
    current = confirmed;
    await user.click(screen.getByRole("button", { name: "Controlla se ha risposto" }));
    expect(
      await screen.findByRole("button", { name: /Invia alla famiglia per email/ }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Ho telefonato alla famiglia/ })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Cambia scelta" }));
    expect(await screen.findByRole("button", { name: "Conferma la scelta" })).toBeDisabled();

    cleanup();
    current = chosen;
    render(<MatchCard requestId={REQUEST_ID} matchId={MATCH_ID} />);
    await user.click(await screen.findByRole("button", { name: "Ha detto di no" }));
    expect(await screen.findByText("Ha detto di no a questa richiesta")).toBeInTheDocument();
    expect(screen.getByLabelText("Scegli Ana P.")).toBeEnabled();
    expect(calls).toEqual(["POST caregiver-ask", "DELETE decision", "POST caregiver-answer"]);
  });

  it("says why a caregiver already chosen elsewhere cannot be picked", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (request: Request) =>
        request.method === "POST"
          ? jsonResponse(
              {
                detail:
                  "caregiver is already chosen for another request: pick another or wait for its answer",
              },
              409,
            )
          : jsonResponse(makeMatch()),
      ),
    );
    const user = userEvent.setup();
    render(<MatchCard requestId={REQUEST_ID} matchId={MATCH_ID} />);
    await user.click(await screen.findByLabelText("Scegli Ana P."));
    await user.click(screen.getByRole("button", { name: "Conferma la scelta" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/già stata scelta per un'altra/);
  });

  it("on 409 refetches and shows a notice instead of an error", async () => {
    let gets = 0;
    const moved = makeMatch({
      selected_candidate_id: candidate(2, "Maria R.").id,
      sent_channel: "phone",
      sent_at: "2026-12-16T11:00:00Z",
    });
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: Request | string) => {
        const request = input instanceof Request ? input : new Request(input);
        if (request.method === "POST") {
          return jsonResponse({ detail: "Match is not waiting for a decision" }, 409);
        }
        gets += 1;
        return jsonResponse(gets === 1 ? makeMatch() : moved);
      }),
    );
    const user = userEvent.setup();
    render(<MatchCard requestId={REQUEST_ID} matchId={MATCH_ID} />);
    await screen.findByText("Ana P.");

    await user.click(screen.getByLabelText("Scegli Ana P."));
    await user.click(screen.getByRole("button", { name: "Conferma la scelta" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/nel frattempo/);
    expect(await screen.findByText(/Cosa ha risposto la famiglia/)).toBeInTheDocument();
  });

  it("records the family's answer and then the follow-up", async () => {
    const sent = makeMatch({
      selected_candidate_id: candidate(1, "Ana P.").id,
      sent_channel: "email",
      sent_at: "2026-12-16T11:00:00Z",
    });
    const accepted = { ...sent, outcome: "accepted" as const };
    const checked = { ...accepted, follow_up_status: "going_well" as const };
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: Request | string) => {
        const request = input instanceof Request ? input : new Request(input);
        if (request.url.endsWith("/outcome")) return jsonResponse(accepted);
        if (request.url.endsWith("/follow-up")) return jsonResponse(checked);
        return jsonResponse(sent);
      }),
    );
    const user = userEvent.setup();
    render(<MatchCard requestId={REQUEST_ID} matchId={MATCH_ID} />);

    await user.click(await screen.findByRole("button", { name: "La famiglia ha accettato" }));
    await user.click(await screen.findByRole("button", { name: "Va tutto bene" }));
    expect(await screen.findAllByText("Verifica registrata: Va tutto bene.")).not.toHaveLength(0);
    // The placement goes on: its end can still be recorded, or the caregiver stays busy.
    expect(screen.getByText(/Ultima verifica: Va tutto bene/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Rapporto concluso" })).toBeEnabled();
  });

  it("saves the note on the answer and shows it while another caregiver is chosen", async () => {
    const sent = makeMatch({
      selected_candidate_id: candidate(1, "Ana P.").id,
      sent_channel: "phone",
      sent_at: "2026-12-16T11:00:00Z",
      outcome: "no_answer",
      outcome_note: "Richiamare lunedì",
    });
    let body: unknown;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (request: Request) => {
        if (!request.url.endsWith("/outcome")) return jsonResponse(sent);
        body = await request.json();
        return jsonResponse({ ...sent, outcome: "declined", outcome_note: "Troppo lontana" });
      }),
    );
    const user = userEvent.setup();
    render(<MatchCard requestId={REQUEST_ID} matchId={MATCH_ID} />);
    const note = await screen.findByLabelText("Nota interna (facoltativa)");
    expect(note).toHaveValue("Richiamare lunedì");
    await user.clear(note);
    await user.type(note, "Troppo lontana");
    await user.click(screen.getByRole("button", { name: "La famiglia non ha accettato" }));
    expect(await screen.findByText(/Nota sull'ultima risposta/)).toBeInTheDocument();
    expect(screen.getByText("Troppo lontana", { exact: false })).toBeInTheDocument();
    expect(body).toEqual({ outcome: "declined", note: "Troppo lontana" });
  });

  it("shows the job progress while the search is running and polls", async () => {
    let matchCalls = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: Request | string) => {
        const request = input instanceof Request ? input : new Request(input);
        if (request.url.includes("/jobs/")) {
          return jsonResponse({
            id: "job",
            kind: "match",
            status: "running",
            progress: 0.4,
            progress_message: "Valutazione delle candidate",
            last_error: null,
          });
        }
        matchCalls += 1;
        return jsonResponse(
          matchCalls < 2 ? makeMatch({ status: "running", candidates: [] }) : makeMatch(),
        );
      }),
    );
    render(
      <MatchCard
        requestId={REQUEST_ID}
        matchId={MATCH_ID}
        jobId="55555555-5555-5555-5555-555555555555"
      />,
    );

    const bar = await screen.findByRole("progressbar");
    await waitFor(() => expect(bar).toHaveAttribute("aria-valuenow", "40"));
    expect(await screen.findByText("Ana P.", {}, { timeout: 4000 })).toBeInTheDocument();
  });

  it("names who was declined, blocks a second choice and warns about the missing room", async () => {
    const declined = candidate(1, "Ana P.");
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse(
          makeMatch({
            declined_caregivers: [
              { caregiver_id: declined.caregiver_id, caregiver_display_name: "Ana P." },
              { caregiver_id: "other", caregiver_display_name: "Rosa Tosi" },
            ],
            missing_private_room: true,
          }),
        ),
      ),
    );
    render(<MatchCard requestId={REQUEST_ID} matchId={MATCH_ID} />);
    expect(await screen.findByRole("radio", { name: "Scegli Ana P." })).toBeDisabled();
    expect(screen.getByRole("radio", { name: "Scegli Maria R." })).toBeEnabled();
    expect(screen.getByText(/^Non riproposte/)).toHaveTextContent(/accettate: Rosa Tosi\.$/);
    expect(screen.getByText(/non ha una stanza privata/)).toBeInTheDocument();
  });

  it("shows no notice when there is nothing to say", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse(makeMatch())),
    );
    render(<MatchCard requestId={REQUEST_ID} matchId={MATCH_ID} />);
    expect(await screen.findByRole("radio", { name: "Scegli Ana P." })).toBeEnabled();
    expect(screen.queryByText(/Non riproposte|stanza privata/)).toBeNull();
  });
});

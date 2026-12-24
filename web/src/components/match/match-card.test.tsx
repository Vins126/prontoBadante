// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { CareRequestOut } from "@/components/requests/labels";

import type { MatchCandidateOut, MatchOut } from "./labels";
import { MatchCard } from "./match-card";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

/** Answers the request of the recap; every other call goes to `answer`. */
function stubApi(answer: (request: Request) => Response | Promise<Response>) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: Request | string) => {
      const request = input instanceof Request ? input : new Request(input);
      return new URL(request.url).pathname === `/requests/${REQUEST_ID}`
        ? jsonResponse(CARE_REQUEST)
        : answer(request);
    }),
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const REQUEST_ID = "11111111-1111-1111-1111-111111111111";
const MATCH_ID = "22222222-2222-2222-2222-222222222222";

const CARE_REQUEST: CareRequestOut = {
  id: REQUEST_ID,
  status: "proposed",
  requester: {
    first_name: "Gloria",
    last_name: "Volta",
    email: "gloria@example.org",
    phone: null,
    relationship_to_recipient: "child",
    prefers_phone_call: false,
  },
  care_recipient: {
    first_name: "Giancarlo",
    birth_year: 1945,
    municipality_code: "037061",
    functional_needs: ["personal_hygiene"],
    languages: ["it"],
    diet: [],
    pets_at_home: false,
    smoking_ok: false,
  },
  municipality_name: "Valsamoggia",
  care_type: "live_in",
  schedule: { weekdays: [1, 2, 3, 4, 5, 6] },
  period: { start: "2027-01-17", end: null },
  private_room_available: true,
  needs_driver: false,
  intimate_care_gender_preference: null,
  free_text: null,
  consent_declared_at: "2026-12-15T10:00:00Z",
  consent_confirmed_at: "2026-12-16T09:00:00Z",
  cost: null,
  created_at: "2026-12-15T10:00:00Z",
  can_be_replaced: false,
  replaces_request_id: null,
  replacement_type: null,
  replacements: [],
};

function candidate(rank: number, name: string): MatchCandidateOut {
  return {
    id: `3333333${rank}-3333-3333-3333-333333333333`,
    caregiver_id: `4444444${rank}-4444-4444-4444-444444444444`,
    caregiver_display_name: name,
    rank,
    score_percent: rank === 1 ? "87.50" : "71.00",
    distance_km: rank === 3 ? null : "4.25",
    criterion_scores: {
      skills_fit: { score: rank === 2 ? 2 : 5, reason: `Esperienza con la demenza (${name})` },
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
    family_accepted_at: null,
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
    stubApi(
      vi.fn(async () => jsonResponse(makeMatch({ status: "failed", candidates: [], error }))),
    );
    render(<MatchCard requestId={REQUEST_ID} matchId={MATCH_ID} />);
    expect(await screen.findByRole("alert")).toHaveTextContent(message);
  });

  it.each([
    ["demo:rules", 1],
    ["meta/muse-ember-1.1", 0],
  ])("says when no AI judged the search: %s", async (model, notices) => {
    stubApi(async () => jsonResponse(makeMatch({ model })));
    render(<MatchCard requestId={REQUEST_ID} matchId={MATCH_ID} />);
    await screen.findByRole("table", { name: "Confronto tra le badanti proposte" });
    expect(screen.queryAllByText(/scritti da regole fisse/)).toHaveLength(notices);
  });

  it("compares the candidates in one table, in rank order, without a favourite", async () => {
    stubApi(async () => jsonResponse(makeMatch()));
    const { container } = render(<MatchCard requestId={REQUEST_ID} matchId={MATCH_ID} />);

    const table = await screen.findByRole("table", { name: "Confronto tra le badanti proposte" });
    expect(
      within(table)
        .getAllByRole("columnheader")
        .map((th) => th.textContent),
    ).toEqual([
      "Ana P.88% di compatibilitàa 4,3 km",
      "Maria R.71% di compatibilitàa 4,3 km",
      "Elena S.71% di compatibilità",
    ]);
    expect(
      within(table)
        .getAllByRole("rowheader")
        .map((th) => th.textContent),
    ).toEqual(["Competenze", "Punti di forza", "Da verificare", "La tua scelta"]);
    const skills = within(table).getByRole("row", { name: /^Competenze/ });
    expect(
      within(skills)
        .getAllByText(/ su 5$/)
        .map((el) => el.textContent),
    ).toEqual(["5 su 5", "2 su 5", "5 su 5"]);
    expect(within(table).getByText("Punto di forza di Ana P.")).toBeInTheDocument();
    expect(within(table).getByText("Punto debole di Ana P.")).toBeInTheDocument();
    for (const button of within(table).getAllByRole("button")) {
      expect(button).toHaveAttribute("aria-pressed", "false");
    }
    expect(
      screen.getByText(/Proposta generata con AI: verifica prima di inviare\./),
    ).toBeInTheDocument();

    const { violations } = await axe.run(container, {
      // jsdom has no layout: contrast is checked in a real browser.
      rules: { "color-contrast": { enabled: false }, region: { enabled: false } },
    });
    expect(violations.map((v) => v.id)).toEqual([]);
  });

  it("keeps every score: the equal ones in one line, each with its reason", async () => {
    stubApi(async () => jsonResponse(makeMatch()));
    render(<MatchCard requestId={REQUEST_ID} matchId={MATCH_ID} />);
    const line = (await screen.findByText("Uguali per tutte:")).closest("summary")!;
    expect(line).toHaveTextContent("lingua 3 su 5, vicinanza 4 su 5.");
    const details = line.closest("details")!;
    expect(details).not.toHaveAttribute("open");
    expect(within(details).getByText("Ana P.: Parla italiano di base")).toBeInTheDocument();
    expect(within(details).getByText("Elena S.: Abita vicino")).toBeInTheDocument();
  });

  it("recalls what the family asked for", async () => {
    stubApi(async () => jsonResponse(makeMatch()));
    render(<MatchCard requestId={REQUEST_ID} matchId={MATCH_ID} />);
    expect(await screen.findByText(/Persona assistita: Giancarlo/)).toHaveTextContent(
      "Valsamoggia",
    );
    expect(screen.getByText(/Assistenza in convivenza \(Lun–Sab\)/)).toBeInTheDocument();
  });

  it("opens a criterion's reason from the keyboard", async () => {
    stubApi(async () => jsonResponse(makeMatch()));
    const user = userEvent.setup();
    render(<MatchCard requestId={REQUEST_ID} matchId={MATCH_ID} />);
    const reason = await screen.findByText("Esperienza con la demenza (Ana P.)");
    const details = reason.closest("details")!;
    expect(details).not.toHaveAttribute("open");

    await user.tab(); // back link
    await user.tab();
    const summary = details.querySelector("summary")!;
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
    stubApi(fetchMock);
    const user = userEvent.setup();
    render(<MatchCard requestId={REQUEST_ID} matchId={MATCH_ID} />);
    await screen.findByRole("columnheader", { name: /Ana P\./ });

    expect(screen.queryByRole("button", { name: "Conferma la scelta" })).toBeNull();
    const choose = screen.getByRole("button", { name: "Scegli Ana P." });
    await user.click(choose);
    expect(choose).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("heading", { name: "Hai scelto Ana P." })).toHaveFocus();
    await user.type(screen.getByLabelText(/Nota per la famiglia/), "Disponibile da gennaio");
    await user.click(screen.getByRole("button", { name: "Conferma la scelta" }));

    expect(await screen.findByRole("button", { name: "Chiedi per email" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /famiglia/ })).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Proposta di badanti" })).toHaveFocus();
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
    stubApi(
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
    expect(await screen.findByRole("button", { name: "Scegli Ana P." })).toHaveAttribute(
      "aria-pressed",
      "false",
    );

    cleanup();
    current = chosen;
    render(<MatchCard requestId={REQUEST_ID} matchId={MATCH_ID} />);
    await user.click(await screen.findByRole("button", { name: "Ha detto di no" }));
    expect(await screen.findByText("Ha detto di no a questa richiesta")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Scegli Ana P." })).toBeEnabled();
    expect(calls).toEqual(["POST caregiver-ask", "DELETE decision", "POST caregiver-answer"]);
  });

  it.each([
    [
      "caregiver is already chosen for another request: pick another or wait for its answer",
      /già stata scelta per un'altra/,
    ],
    ["caregiver already works in these hours: pick another", /lavora già con un'altra famiglia/],
  ])("says why a caregiver cannot be picked: %s", async (detail, notice) => {
    stubApi(
      vi.fn(async (request: Request) =>
        request.method === "POST" ? jsonResponse({ detail }, 409) : jsonResponse(makeMatch()),
      ),
    );
    const user = userEvent.setup();
    render(<MatchCard requestId={REQUEST_ID} matchId={MATCH_ID} />);
    await user.click(await screen.findByRole("button", { name: "Scegli Ana P." }));
    await user.click(screen.getByRole("button", { name: "Conferma la scelta" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(notice);
  });

  it("on 409 refetches and shows a notice instead of an error", async () => {
    let gets = 0;
    const moved = makeMatch({
      selected_candidate_id: candidate(2, "Maria R.").id,
      sent_channel: "phone",
      sent_at: "2026-12-16T11:00:00Z",
    });
    stubApi(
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
    await screen.findByRole("columnheader", { name: /Ana P\./ });

    await user.click(screen.getByRole("button", { name: "Scegli Ana P." }));
    await user.click(screen.getByRole("button", { name: "Conferma la scelta" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/nel frattempo/);
    expect(await screen.findByText(/Cosa ha risposto la famiglia/)).toBeInTheDocument();
  });

  it("shows a yes given from the family's page and leaves the confirmation to the operator", async () => {
    const sent = makeMatch({
      selected_candidate_id: candidate(1, "Ana P.").id,
      sent_channel: "email",
      sent_at: "2026-12-16T11:00:00Z",
      family_accepted_at: "2026-12-16T12:30:00Z",
    });
    stubApi(async () => jsonResponse(sent));
    render(<MatchCard requestId={REQUEST_ID} matchId={MATCH_ID} />);
    expect(await screen.findByText(/ha accettato dalla sua pagina/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "La famiglia ha accettato" })).toBeEnabled();
  });

  it("records the family's answer and then the follow-up", async () => {
    const sent = makeMatch({
      selected_candidate_id: candidate(1, "Ana P.").id,
      sent_channel: "email",
      sent_at: "2026-12-16T11:00:00Z",
    });
    const accepted = { ...sent, outcome: "accepted" as const };
    const checked = { ...accepted, follow_up_status: "going_well" as const };
    stubApi(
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
    stubApi(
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
    stubApi(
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
    expect(
      await screen.findByRole("columnheader", { name: /Ana P\./ }, { timeout: 4000 }),
    ).toBeInTheDocument();
  });

  it("names who was declined, blocks a second choice and warns about the missing room", async () => {
    const declined = candidate(1, "Ana P.");
    stubApi(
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
    expect(await screen.findByRole("button", { name: "Scegli Ana P." })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Scegli Maria R." })).toBeEnabled();
    expect(screen.getByText(/^Non riproposte/)).toHaveTextContent(/accettate: Rosa Tosi\.$/);
    expect(screen.getByText(/non ha una stanza privata/)).toBeInTheDocument();
  });

  it("shows no notice when there is nothing to say", async () => {
    stubApi(vi.fn(async () => jsonResponse(makeMatch())));
    render(<MatchCard requestId={REQUEST_ID} matchId={MATCH_ID} />);
    expect(await screen.findByRole("button", { name: "Scegli Ana P." })).toBeEnabled();
    await screen.findByText(/^Persona assistita:/);
    expect(screen.queryByText(/Non riproposte|non ha una stanza privata/)).toBeNull();
  });
});

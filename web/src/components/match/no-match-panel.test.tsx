// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { CareRequestOut } from "@/components/requests/labels";

import type { AlternativeOut, AlternativesOut } from "./alternatives";
import { MatchCard } from "./match-card";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

const REQUEST_ID = "11111111-1111-1111-1111-111111111111";
const MATCH_ID = "22222222-2222-2222-2222-222222222222";

const emptyMatch = {
  id: MATCH_ID,
  status: "completed",
  candidates: [],
  error: null,
  declined_caregivers: [],
  missing_private_room: false,
};

const careRequest = {
  id: REQUEST_ID,
  status: "in_review",
  requester: {
    first_name: "Paola",
    last_name: "Prova",
    email: "paola@example.org",
    phone: "+39 000 1234567",
    prefers_phone_call: true,
  },
  care_recipient: { pets_at_home: false, smoking_ok: false },
  care_type: "day",
  schedule: { weekdays: [1, 2, 3], start_time: "08:00:00", end_time: "20:00:00" },
  period: { start: "2027-01-11", end: null },
  private_room_available: null,
  needs_driver: false,
} as unknown as CareRequestOut;

const maria: AlternativeOut = {
  caregiver_id: "44444441-4444-4444-4444-444444444444",
  caregiver_display_name: "Maria Rossi",
  caregiver_first_name: "Maria",
  distance_km: 4.2,
  differences: [
    {
      filter: "schedule_overlap",
      requested_it: "Lun-Mer, 08:00-20:00",
      offered_it: "Lun-Mer, 08:00-14:00",
      health_related: false,
    },
  ],
};
const elena: AlternativeOut = {
  caregiver_id: "44444442-4444-4444-4444-444444444444",
  caregiver_display_name: "Elena Bianchi",
  caregiver_first_name: "Elena",
  distance_km: 0,
  differences: [
    {
      filter: "condition_skills",
      requested_it: "esperienza con demenza e orientamento",
      offered_it: "manca demenza e orientamento",
      health_related: true,
    },
  ],
};

interface Call {
  method: string;
  path: string;
  body: unknown;
}

function stubApi(
  overrides: { request?: Partial<CareRequestOut>; found?: Partial<AlternativesOut> } = {},
  postStatus = 200,
): Call[] {
  const calls: Call[] = [];
  const json = (body: unknown, status = 200) =>
    new Response(JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: Request) => {
      const path = new URL(input.url).pathname;
      if (input.method !== "GET") {
        const text = await input.text();
        calls.push({ method: input.method, path, body: text ? JSON.parse(text) : null });
        if (postStatus !== 200) return json({ detail: "conflict" }, postStatus);
        if (path.endsWith("/matches")) return json({ match_id: "m2", job_id: "j2" }, 202);
        return json({});
      }
      if (path.endsWith("/alternatives")) {
        return json({
          matching_now: 0,
          alternatives: [maria, elena],
          last_contact: null,
          ...overrides.found,
        });
      }
      if (path.startsWith("/matches/")) return json(emptyMatch);
      return json({ ...careRequest, ...overrides.request });
    }),
  );
  return calls;
}

const show = () => render(<MatchCard requestId={REQUEST_ID} matchId={MATCH_ID} />);

beforeEach(() => push.mockReset());
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("NoMatchPanel", () => {
  it("lists the closest caregivers with what was asked and what they offer", async () => {
    stubApi();
    show();
    const card = (await screen.findByText("Maria Rossi")).closest("li")!;
    expect(within(card).getByText("Giorni e orari")).toBeInTheDocument();
    expect(within(card).getByText("Richiesto: Lun-Mer, 08:00-20:00")).toBeInTheDocument();
    expect(within(card).getByText("Lei: Lun-Mer, 08:00-14:00")).toBeInTheDocument();
    expect(within(card).queryByText(/non basta/)).not.toBeInTheDocument();
    const other = screen.getByText("Elena Bianchi").closest("li")!;
    expect(within(card).getByText("a circa 4,2 km")).toBeInTheDocument();
    expect(within(other).getByText("nello stesso comune")).toBeInTheDocument();
    expect(within(other).getByText(/Cambiare la richiesta non basta/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "+39 000 1234567" })).toHaveAttribute(
      "href",
      "tel:+390001234567",
    );
  });

  it("drafts the email from the chosen caregivers, without surnames or care needs", async () => {
    const calls = stubApi();
    const user = userEvent.setup();
    show();
    await user.click(await screen.findByLabelText("Proponi Maria Rossi"));
    await user.click(screen.getByLabelText("Proponi Elena Bianchi"));
    const box = screen.getByLabelText<HTMLTextAreaElement>("Messaggio per la famiglia");
    expect(box.value).toContain("Lun-Mer, 08:00-14:00");
    expect(box.value).toContain("Elena");
    expect(box.value).toContain("spiegarti a voce");
    expect(box.value).not.toMatch(/demenza|Rossi|Bianchi/);

    await user.type(box, " A presto.");
    await user.click(screen.getByLabelText("Proponi Elena Bianchi"));
    expect(box.value).toMatch(/A presto\.$/); // the operator's text is not overwritten
    await user.click(screen.getByRole("button", { name: "Invia per email" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]).toEqual({
      method: "POST",
      path: `/requests/${REQUEST_ID}/family-contact`,
      body: { channel: "email", message_it: box.value },
    });
  });

  it("records a phone call without a text", async () => {
    const calls = stubApi();
    const user = userEvent.setup();
    show();
    await user.click(await screen.findByRole("button", { name: "Ho telefonato alla famiglia" }));
    await waitFor(() => expect(calls[0]?.body).toEqual({ channel: "phone", message_it: null }));
  });

  it("saves the agreed changes, searches again and opens the new search", async () => {
    const calls = stubApi();
    const user = userEvent.setup();
    show();
    await user.click(await screen.findByRole("button", { name: "Modifica la richiesta" }));
    const to = screen.getByLabelText("Alle ore");
    await user.clear(to);
    await user.click(screen.getByRole("button", { name: "Salva e cerca di nuovo" }));
    expect(screen.getByRole("alert")).toHaveTextContent("orario");
    expect(calls).toHaveLength(0);

    await user.type(to, "07:00");
    await user.click(screen.getByRole("button", { name: "Salva e cerca di nuovo" }));
    expect(screen.getByRole("alert")).toHaveTextContent("dopo quello di inizio");
    expect(calls).toHaveLength(0);

    await user.clear(to);
    await user.type(to, "14:00");
    await user.click(screen.getByLabelText("Mercoledì"));
    await user.click(screen.getByRole("button", { name: "Salva e cerca di nuovo" }));
    await waitFor(() =>
      expect(push).toHaveBeenCalledWith(`/operatore/richieste/${REQUEST_ID}/match/m2?job=j2`),
    );
    expect(calls.map((c) => `${c.method} ${c.path}`)).toEqual([
      `PUT /requests/${REQUEST_ID}/terms`,
      `POST /requests/${REQUEST_ID}/matches`,
    ]);
    expect(calls[0].body).toEqual({
      care_type: "day",
      schedule: { weekdays: [1, 2], start_time: "08:00", end_time: "14:00" },
      period: { start: "2027-01-11", end: null },
      private_room_available: null,
      needs_driver: false,
      pets_at_home: false,
      smoking_ok: false,
    });
  });

  it("does not search again when saving the changes fails", async () => {
    const calls = stubApi({}, 409);
    const user = userEvent.setup();
    show();
    await user.click(await screen.findByRole("button", { name: "Modifica la richiesta" }));
    await user.click(screen.getByRole("button", { name: "Salva e cerca di nuovo" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(push).not.toHaveBeenCalled();
  });

  it("offers a new search when someone has become available", async () => {
    const calls = stubApi({ found: { matching_now: 1 } });
    const user = userEvent.setup();
    show();
    await user.click(await screen.findByRole("button", { name: "Cerca di nuovo" }));
    await waitFor(() => expect(push).toHaveBeenCalled());
    expect(calls.map((c) => c.path)).toEqual([`/requests/${REQUEST_ID}/matches`]);
  });

  it("still offers the contact when nobody is close, and nothing once the request moved on", async () => {
    stubApi({ found: { alternatives: [] } });
    const { unmount } = show();
    expect(await screen.findByText(/nemmeno di abbastanza vicine/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Invia per email" })).toBeEnabled();
    unmount();

    stubApi({ request: { status: "placed" } });
    show();
    expect(await screen.findByText(/la richiesta è andata avanti/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Invia per email" })).not.toBeInTheDocument();
  });
});

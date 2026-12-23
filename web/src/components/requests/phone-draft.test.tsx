// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { FAMILY_DRAFT_STORAGE_KEY } from "@/components/family/storage";

import { formDraftFromCall, type PhoneDraft } from "./phone-draft";
import { PhoneDraftList } from "./phone-draft-list";
import { PhoneDraftPage } from "./phone-draft-page";

const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace }) }));

const CALL: PhoneDraft = {
  id: "11111111-1111-1111-1111-111111111111",
  first_name: "Anna",
  phone: "+390001234567",
  created_at: "2026-12-23T10:00:00Z",
  consent_declared_at: "2026-12-23T10:00:00Z",
  municipality_name: "Bologna",
  municipality_province: "BO",
  answers: {
    requester_first_name: "Anna",
    relationship_to_recipient: "child",
    recipient_first_name: "Maria",
    birth_year: 1942,
    municipality_code: "037006",
    functional_needs: ["cooking"],
    care_type: "hourly",
    weekdays: [1, 3],
    start_time: "09:00:00",
    end_time: "13:00:00",
    start_date: "2099-01-04",
  },
};

let sent: { method: string; path: string; body: unknown }[];
let refuse: Response | null;

beforeEach(() => {
  sent = [];
  refuse = null;
  vi.stubGlobal("fetch", async (request: Request) => {
    const path = new URL(request.url).pathname;
    if (request.method === "GET")
      return refuse ?? Response.json(path === "/phone-drafts" ? [CALL] : CALL);
    const text = await request.text();
    sent.push({ method: request.method, path, body: text ? JSON.parse(text) : null });
    if (request.method === "DELETE") return new Response(null, { status: 204 });
    return Response.json(
      { id: "r1", status: "submitted", message_it: "Richiesta creata." },
      { status: 201 },
    );
  });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  replace.mockReset();
  sessionStorage.clear();
});

it("lists who called, with a link to the answers", async () => {
  render(<PhoneDraftList />);
  expect(
    await screen.findByRole("heading", { name: "Telefonate da completare (1)" }),
  ).toBeVisible();
  expect(screen.getByRole("link", { name: /Controlla le risposte *di Anna/ })).toHaveAttribute(
    "href",
    `/operatore/telefonate/${CALL.id}`,
  );
});

it("turns the voice answers into the form, never the consent", () => {
  const draft = formDraftFromCall(CALL);
  expect(draft).toMatchObject({
    relationship: "child",
    recipientFirstName: "Maria",
    recipientBirthYear: "1942",
    municipality: { istat_code: "037006", name: "Bologna", province: "BO" },
    startTime: "09:00",
    requesterPhone: "+390001234567",
    requesterEmail: "",
    consentHealthData: false,
  });
  const own = formDraftFromCall({
    ...CALL,
    municipality_name: null,
    answers: {
      requester_first_name: "Rosa",
      relationship_to_recipient: "self",
      functional_needs: [],
      weekdays: [],
    },
  });
  expect(own.recipientFirstName).toBe("Rosa");
  expect(own.municipality).toBeNull();
});

it("goes through every question, asks the consent again and creates the request", async () => {
  const user = userEvent.setup();
  const { container } = render(<PhoneDraftPage draftId={CALL.id} />);
  expect(await screen.findByRole("link", { name: "+390001234567" })).toHaveAttribute(
    "href",
    "tel:+390001234567",
  );
  expect(await screen.findByText(/Domanda 1 di/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Chiamatemi|Continua più tardi/ })).toBeNull();
  expect((await axe.run(container)).violations).toEqual([]);

  const next = () => user.click(screen.getByRole("button", { name: "Avanti" }));
  while (!screen.queryByLabelText(/Il tuo cognome/)) await next();
  await user.type(screen.getByLabelText(/Il tuo cognome/), "Prova");
  await user.type(screen.getByLabelText(/La tua email/), "anna.prova@example.org");
  await next();
  const consent = screen.getByRole("checkbox");
  expect(consent).not.toBeChecked();
  await user.click(consent);
  await next();
  await user.click(screen.getByRole("button", { name: "Invia richiesta" }));

  await waitFor(() => expect(replace).toHaveBeenCalledWith("/operatore/richieste/r1"));
  expect(sent).toHaveLength(1);
  expect(sent[0]).toMatchObject({
    method: "POST",
    path: `/phone-drafts/${CALL.id}/request`,
    body: { care_recipient: { birth_year: 1942, functional_needs: ["cooking"] } },
  });
  // The answers of a family never stay in the browser of the office.
  expect(sessionStorage.getItem(FAMILY_DRAFT_STORAGE_KEY)).toBeNull();
});

it("throws the answers away only after a second click", async () => {
  const user = userEvent.setup();
  render(<PhoneDraftPage draftId={CALL.id} />);
  await user.click(await screen.findByRole("button", { name: "Non serve più" }));
  expect(sent).toEqual([]);
  await user.click(screen.getByRole("button", { name: "Sì, elimina le risposte" }));
  await waitFor(() => expect(replace).toHaveBeenCalledWith("/operatore"));
  expect(sent[0]).toMatchObject({ method: "DELETE", path: `/phone-drafts/${CALL.id}` });
});

it("says when a colleague has already completed it", async () => {
  refuse = Response.json({ detail: "phone draft not found" }, { status: 404 });
  render(<PhoneDraftPage draftId={CALL.id} />);
  expect(await screen.findByText(/già stata completata o eliminata/)).toBeInTheDocument();
});

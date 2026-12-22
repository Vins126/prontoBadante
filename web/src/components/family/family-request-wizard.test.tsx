// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { renderToString } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";

import { FamilyRequestWizard } from "./family-request-wizard";
import {
  FAMILY_DRAFT_STORAGE_KEY,
  KEPT_FAMILY_DRAFT_STORAGE_KEY,
  keepFamilyDraft,
  saveFamilyDraft,
} from "./storage";
import { DEFAULT_DRAFT, type FamilyFormDraft, type StepId } from "./types";
import { getActiveSteps, todayInRomeIso } from "./validation";

const BOLOGNA = { istat_code: "037006", name: "Bologna", province: "BO", cap: "40121" };

const COMPLETE: FamilyFormDraft = {
  ...DEFAULT_DRAFT,
  relationship: "child",
  recipientFirstName: "Anna",
  recipientBirthYear: "1942",
  municipality: BOLOGNA,
  functionalNeeds: ["cooking"],
  careType: "live_in",
  weekdays: [1, 2],
  periodStart: "2099-01-10",
  privateRoomAvailable: true,
  requesterFirstName: "Giulia",
  requesterLastName: "Rossi",
  requesterEmail: "giulia@example.org",
  consentHealthData: true,
};

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function openAt(step: StepId, draft: FamilyFormDraft = COMPLETE) {
  saveFamilyDraft({ version: 1, step, draft });
  return render(<FamilyRequestWizard />);
}

async function seriousViolations(container: Element): Promise<string[]> {
  const { violations } = await axe.run(container, {
    // jsdom has no layout: contrast is checked in a real browser.
    rules: { "color-contrast": { enabled: false }, region: { enabled: false } },
  });
  return violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map((v) => `${v.id}: ${v.nodes[0]?.html}`);
}

afterEach(() => {
  cleanup();
  window.sessionStorage.clear();
  window.localStorage.clear();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("FamilyRequestWizard", () => {
  it.each(getActiveSteps(COMPLETE))(
    "step %s: one question, labelled fields, no serious axe violation",
    async (step) => {
      const { container } = openAt(step);
      expect(screen.getAllByRole("heading", { level: 2 })).toHaveLength(1);
      if (step !== "summary") {
        // Questions inside a screen, such as "Ci sono animali in casa?", are nested groups.
        const groups = container.querySelectorAll("fieldset:not(fieldset fieldset), h2 > label");
        expect(groups).toHaveLength(1);
      }
      for (const field of container.querySelectorAll("input, select, textarea")) {
        expect(field).toHaveAccessibleName();
      }
      expect(screen.getByRole("button", { name: "Chiamatemi" })).toBeInTheDocument();
      expect(await seriousViolations(container)).toEqual([]);
    },
  );

  it("shows errors accessibly and does not move on without an answer", async () => {
    const user = userEvent.setup();
    const { container } = openAt("recipient_identity", DEFAULT_DRAFT);
    await user.click(screen.getByRole("button", { name: "Avanti" }));
    expect(screen.getByLabelText(/^Nome/)).toHaveAccessibleDescription(
      "Inserisci il nome della persona da assistere.",
    );
    expect(screen.getAllByRole("alert")).toHaveLength(2);
    expect(await seriousViolations(container)).toEqual([]);
  });

  it("shows the hours and the start date already filled in", async () => {
    const user = userEvent.setup();
    const empty = {
      ...COMPLETE,
      careType: "" as const,
      startTime: "",
      endTime: "",
      periodStart: "",
    };
    openAt("care_type", empty);
    await user.click(screen.getByLabelText(/Di giorno/));
    await user.click(screen.getByRole("button", { name: "Avanti" }));
    expect(screen.getByLabelText(/Orario di inizio/)).toHaveValue("08:00");
    expect(screen.getByLabelText(/Orario di fine/)).toHaveValue("14:00");
    expect(screen.getByText("Dalle 08:00 alle 14:00: 6 ore.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Avanti" }));
    expect(screen.getByLabelText(/Data di inizio/)).toHaveValue(todayInRomeIso());
    await user.click(screen.getByRole("button", { name: "Avanti" }));
    expect(screen.queryByLabelText(/Data di inizio/)).not.toBeInTheDocument();
  });

  it("explains an end before the start and focuses it", async () => {
    const user = userEvent.setup();
    const draft = { ...COMPLETE, careType: "day" as const, startTime: "15:30", endTime: "18:00" };
    const { container } = openAt("schedule", draft);
    await user.selectOptions(screen.getByLabelText(/Orario di fine/), "12:30");
    await user.click(screen.getByRole("button", { name: "Avanti" }));
    const end = screen.getByLabelText(/Orario di fine/);
    expect(end).toHaveAccessibleDescription(/deve essere dopo quello di inizio/);
    await waitFor(() => expect(end).toHaveFocus());
    expect(await seriousViolations(container)).toEqual([]);
  });

  it("keeps the answers after a reload and when going back", async () => {
    const user = userEvent.setup();
    const { unmount } = render(<FamilyRequestWizard />);
    await user.click(screen.getByLabelText("Per un genitore"));
    await user.click(screen.getByRole("button", { name: "Avanti" }));
    await user.type(screen.getByLabelText(/^Nome/), "Anna");

    unmount();
    render(<FamilyRequestWizard />);
    expect(screen.getByLabelText(/^Nome/)).toHaveValue("Anna");

    await user.click(screen.getByRole("button", { name: "Indietro" }));
    expect(screen.getByLabelText("Per un genitore")).toBeChecked();
    await user.click(screen.getByRole("button", { name: "Avanti" }));
    expect(screen.getByLabelText(/^Nome/)).toHaveValue("Anna");
  });

  it("survives corrupted saved data and renders without the browser storage", () => {
    window.sessionStorage.setItem(
      FAMILY_DRAFT_STORAGE_KEY,
      '{"version":1,"draft":{"weekdays":"x"}}',
    );
    render(<FamilyRequestWizard />);
    expect(screen.getByText("Domanda 1 di 15")).toBeInTheDocument();
    expect(renderToString(<FamilyRequestWizard />)).toContain("Prepariamo le domande");
  });

  it.each([
    ["diet_cooking", "Ci sono abitudini da rispettare?"],
    ["religious_practices", "Ci sono abitudini da rispettare?"],
    ["pets", "Tre domande veloci"],
    ["smoking", "Tre domande veloci"],
    ["driver", "Tre domande veloci"],
  ])("opens a draft saved on the old step %s with its answers", async (oldStep, title) => {
    const user = userEvent.setup();
    const draft = { ...COMPLETE, religiousPracticesToRespect: "Messa", smokingOk: true };
    window.sessionStorage.setItem(
      FAMILY_DRAFT_STORAGE_KEY,
      JSON.stringify({ version: 1, step: oldStep, draft }),
    );
    render(<FamilyRequestWizard />);
    expect(screen.getByRole("heading", { level: 2 })).toHaveTextContent(title);
    if (title.startsWith("Ci sono")) {
      expect(screen.getByLabelText("Pratiche religiose da rispettare")).toHaveValue("Messa");
    } else {
      const smoking = screen.getByRole("group", { name: "Va bene una badante che fuma?" });
      expect(within(smoking).getByLabelText("Sì")).toBeChecked();
      await user.click(within(smoking).getByLabelText("No"));
      expect(within(smoking).getByLabelText("No")).toBeChecked();
    }
  });

  it("chooses the municipality with the keyboard", async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse([BOLOGNA])),
    );
    const { container } = openAt("municipality", { ...COMPLETE, municipality: null });
    await user.click(screen.getByRole("button", { name: /scelgo solo il comune/ }));
    const box = screen.getByRole("combobox", { name: "Dove serve l'assistenza?" });
    await user.type(box, "bolo");
    expect(await screen.findByRole("option", { name: /Bologna/ })).toBeInTheDocument();
    expect(await seriousViolations(container)).toEqual([]);
    await user.keyboard("{Enter}");
    expect(screen.getByText("Comune selezionato")).toBeInTheDocument();
    expect(screen.queryByRole("option")).not.toBeInTheDocument();
  });

  it("chooses the street, completes the house number and sends it", async () => {
    const user = userEvent.setup();
    const street = {
      street: "Via Emilia Est",
      house_number: null,
      postal_code: "41121",
      municipality: { istat_code: "036023", name: "Modena", province: "MO", cap: "41121" },
      lat: 44.64,
      lon: 10.94,
    };
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse([street])),
    );
    const { container } = openAt("municipality", { ...COMPLETE, municipality: null });
    await user.type(screen.getByRole("combobox"), "via emilia est, modena");
    const label = "Via Emilia Est, 41121 Modena (MO)";
    expect(await screen.findByRole("option", { name: label })).toBeInTheDocument();
    expect(await seriousViolations(container)).toEqual([]);
    await user.keyboard("{Enter}");
    await waitFor(() => expect(screen.getByLabelText(/Numero civico/)).toHaveFocus());
    await user.keyboard("100");
    expect(screen.getByText("Via Emilia Est 100, 41121 Modena (MO)")).toBeInTheDocument();
    expect(await seriousViolations(container)).toEqual([]);

    const stored = JSON.parse(window.sessionStorage.getItem(FAMILY_DRAFT_STORAGE_KEY)!);
    expect(stored.draft.municipality.istat_code).toBe("036023");
    expect(stored.draft.address).toMatchObject({ house_number: "100", lat: 44.64, lon: 10.94 });
    // Falling back to the municipality forgets the street.
    await user.click(screen.getByRole("button", { name: "Cambia indirizzo" }));
    expect(screen.getByRole("combobox")).toHaveValue("");
  });

  it("sends only name and phone to be called back, then the form can go on", async () => {
    const user = userEvent.setup();
    const bodies: unknown[] = [];
    let up = false;
    vi.stubGlobal("fetch", async (request: Request) => {
      expect(new URL(request.url).pathname).toBe("/family/callbacks");
      bodies.push(await request.json());
      return up ? new Response(null, { status: 204 }) : Response.json({}, { status: 503 });
    });
    const { container } = openAt("needs", {
      ...COMPLETE,
      requesterFirstName: "",
      requesterPhone: "",
      prefersPhoneCall: false,
    });
    await user.click(screen.getByRole("button", { name: "Chiamatemi" }));
    expect(screen.getByText(/Li cancelliamo dopo la telefonata/)).toBeInTheDocument();
    expect(await seriousViolations(container)).toEqual([]);
    await user.click(screen.getByRole("button", { name: "Chiamatemi" }));
    expect(bodies).toEqual([]);
    await user.type(screen.getByLabelText(/Il tuo nome/), "Giulia");
    await user.type(screen.getByLabelText(/numero di telefono/), "+39 000 1234567");
    await user.click(screen.getByRole("button", { name: "Chiamatemi" }));
    // Not sent: it says so and keeps what was typed.
    expect(await screen.findByRole("alert")).toHaveTextContent(/non disponibile/);
    expect(screen.getByLabelText(/Il tuo nome/)).toHaveValue("Giulia");
    up = true;
    await user.click(screen.getByRole("button", { name: "Chiamatemi" }));

    const heading = await screen.findByRole("heading", { name: "Ti chiamiamo noi" });
    await waitFor(() => expect(heading).toHaveFocus());
    expect(bodies.at(-1)).toEqual({ first_name: "Giulia", phone: "+39 000 1234567" });
    expect(await seriousViolations(container)).toEqual([]);
    expect(screen.getByRole("link", { name: "Ho finito" })).toHaveAttribute("href", "/");

    await user.click(screen.getByRole("button", { name: "Rispondi alle domande" }));
    expect(screen.getByRole("heading", { level: 2 })).toHaveTextContent("In cosa serve aiuto?");
    expect(screen.getByRole("note")).toHaveTextContent("Ti chiamiamo noi");
    const stored = JSON.parse(window.sessionStorage.getItem(FAMILY_DRAFT_STORAGE_KEY)!);
    expect(stored.draft).toMatchObject({ requesterFirstName: "Giulia", prefersPhoneCall: true });
  });

  it("edits an answer from the summary, then sends once and clears the saved data", async () => {
    const user = userEvent.setup();
    const bodies: unknown[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (req: Request) => {
        bodies.push(await req.json());
        return jsonResponse(
          { id: "x", status: "submitted", message_it: "Richiesta ricevuta." },
          201,
        );
      }),
    );
    openAt("summary");
    await user.click(screen.getByRole("button", { name: "Modifica: Persona assistita" }));
    await user.clear(screen.getByLabelText(/^Nome/));
    await user.type(screen.getByLabelText(/^Nome/), "Rosa");
    await user.click(screen.getByRole("button", { name: "Salva" }));
    expect(screen.getByText(/Rosa, nato\/a nel 1942/)).toBeInTheDocument();

    await user.dblClick(screen.getByRole("button", { name: "Invia richiesta" }));
    expect(await screen.findByRole("heading", { name: "Richiesta inviata" })).toBeInTheDocument();
    expect(bodies).toHaveLength(1);
    expect(bodies[0]).toMatchObject({ care_recipient: { first_name: "Rosa" } });
    expect(window.sessionStorage.getItem(FAMILY_DRAFT_STORAGE_KEY)).toBeNull();
  });

  it("keeps every answer when sending fails and links to the wrong one", async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse(
          { detail: [{ loc: ["body", "requester", "email"], msg: "x", type: "value_error" }] },
          422,
        ),
      ),
    );
    openAt("summary");
    await user.click(screen.getByRole("button", { name: "Invia richiesta" }));
    await user.click(await screen.findByRole("button", { name: /^Correggi/ }));
    await waitFor(() =>
      expect(screen.getByLabelText(/La tua email/)).toHaveValue("giulia@example.org"),
    );
  });
});

describe("continue later", () => {
  const kept = () => window.localStorage.getItem(KEPT_FAMILY_DRAFT_STORAGE_KEY);
  const DAY = 24 * 60 * 60 * 1000;

  /** Closing the tab empties sessionStorage only. */
  function reopenTab() {
    cleanup();
    window.sessionStorage.clear();
    return render(<FamilyRequestWizard />);
  }

  it("saves nothing beyond the tab until the person chooses it", async () => {
    const user = userEvent.setup();
    openAt("languages");
    await user.click(screen.getByRole("button", { name: "Continua più tardi" }));
    expect(screen.getByText(/anche quelle sulla salute/)).toBeInTheDocument();
    expect(kept()).toBeNull();
    await user.click(screen.getByRole("button", { name: "Non salvare" }));
    expect(kept()).toBeNull();
    reopenTab();
    expect(screen.queryByRole("button", { name: "Continua da dove eri" })).toBeNull();
  });

  it("starts again from the same question after closing the tab, with later changes", async () => {
    const user = userEvent.setup();
    const { container } = openAt("free_text");
    await user.click(screen.getByRole("button", { name: "Continua più tardi" }));
    expect(await seriousViolations(container)).toEqual([]);
    await user.click(screen.getByRole("button", { name: "Salva su questo dispositivo" }));
    expect(screen.getByRole("heading", { level: 2 })).toHaveFocus();
    expect(await seriousViolations(container)).toEqual([]);
    await user.click(screen.getByRole("button", { name: "Continua adesso" }));
    await user.type(screen.getByRole("textbox"), "Ama il cinema");

    const reopened = reopenTab();
    expect(reopened.container).not.toHaveTextContent("Anna");
    expect(await seriousViolations(reopened.container)).toEqual([]);
    await user.click(screen.getByRole("button", { name: "Continua da dove eri" }));
    expect(screen.getByRole("textbox")).toHaveValue("Ama il cinema");
    // The consent is given when sending, never stored.
    expect(JSON.parse(kept()!).draft.consentHealthData).toBe(false);
  });

  it("deletes the saved answers on request, from the form and on return", async () => {
    const user = userEvent.setup();
    openAt("languages");
    await user.click(screen.getByRole("button", { name: "Continua più tardi" }));
    await user.click(screen.getByRole("button", { name: "Salva su questo dispositivo" }));
    await user.click(screen.getByRole("button", { name: "Cancella le risposte salvate" }));
    expect(kept()).toBeNull();
    await user.click(screen.getByRole("button", { name: "Avanti" }));
    expect(kept()).toBeNull();

    keepFamilyDraft({ version: 1, step: "languages", draft: COMPLETE });
    reopenTab();
    await user.click(screen.getByRole("button", { name: "Cancella e ricomincia" }));
    expect(kept()).toBeNull();
    expect(screen.getByRole("heading", { level: 2 })).toHaveTextContent("Per chi");
  });

  it("deletes expired answers without offering them", () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    keepFamilyDraft({ version: 1, step: "languages", draft: COMPLETE });
    vi.setSystemTime(Date.now() + 7 * DAY - 1000);
    reopenTab();
    expect(screen.getByRole("button", { name: "Continua da dove eri" })).toBeInTheDocument();
    vi.setSystemTime(Date.now() + 2000);
    reopenTab();
    expect(screen.queryByRole("button", { name: "Continua da dove eri" })).toBeNull();
    expect(kept()).toBeNull();
  });

  it("does not bring back a copy deleted from another tab", async () => {
    const user = userEvent.setup();
    keepFamilyDraft({ version: 1, step: "free_text", draft: COMPLETE });
    reopenTab();
    await user.click(screen.getByRole("button", { name: "Continua da dove eri" }));
    window.localStorage.clear();
    await user.type(screen.getByRole("textbox"), "x");
    expect(kept()).toBeNull();
  });

  it("says so when the browser refuses to save", async () => {
    const user = userEvent.setup();
    openAt("languages");
    await user.click(screen.getByRole("button", { name: "Continua più tardi" }));
    const setItem = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("full", "QuotaExceededError");
    });
    await user.click(screen.getByRole("button", { name: "Salva su questo dispositivo" }));
    expect(screen.getByRole("alert")).toHaveTextContent("non permette di salvare");
    setItem.mockRestore();
  });

  it("deletes the saved answers after sending", async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse({ id: "1", status: "submitted", message_it: "Ricevuta." }, 201),
      ),
    );
    keepFamilyDraft({ version: 1, step: "summary", draft: COMPLETE });
    openAt("summary");
    await user.click(screen.getByRole("button", { name: "Invia richiesta" }));
    await screen.findByRole("heading", { name: "Richiesta inviata" });
    expect(kept()).toBeNull();
  });
});

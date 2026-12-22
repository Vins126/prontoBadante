// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, describe, expect, it, vi } from "vitest";

import { CaregiverApplicationForm } from "./caregiver-application-form";
import { getRomeTodayIso } from "./form-state";
import type { CaregiverApplicationIn, MunicipalityOut, SkillOut } from "./labels";
import { CAREGIVER_DRAFT_STORAGE_KEY } from "./storage";

const MOCK_SKILLS: SkillOut[] = [
  { code: "personal_care", kind: "activity", label_it: "Igiene e cura della persona" },
  { code: "companionship", kind: "activity", label_it: "Compagnia e relazione" },
  { code: "dementia", kind: "condition", label_it: "Demenza / Alzheimer" },
];

const MOCK_MUNICIPALITIES: MunicipalityOut[] = [
  { istat_code: "037006", name: "Bologna", province: "BO", cap: "40121" },
  { istat_code: "037008", name: "Budrio", province: "BO", cap: "40054" },
];

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function createFetchMock(
  onSubmit: (payload: CaregiverApplicationIn) => Response | Promise<Response>,
) {
  return vi.fn(async (input: RequestInfo | URL) => {
    const req = input instanceof Request ? input : new Request(input);
    const url = new URL(req.url);

    if (url.pathname === "/reference/skills" && req.method === "GET") {
      return jsonResponse(MOCK_SKILLS);
    }

    if (url.pathname === "/reference/municipalities" && req.method === "GET") {
      const q = (url.searchParams.get("q") ?? "").toLowerCase();
      const filtered = MOCK_MUNICIPALITIES.filter((m) => m.name.toLowerCase().startsWith(q));
      return jsonResponse(filtered);
    }

    if (url.pathname === "/caregivers/applications" && req.method === "POST") {
      const body = (await req.json()) as CaregiverApplicationIn;
      return onSubmit(body);
    }

    throw new Error(`Unexpected request: ${req.method} ${url.pathname}`);
  });
}

async function completeSteps1To7(user: ReturnType<typeof userEvent.setup>) {
  // Step 1: Dati personali
  await user.type(screen.getByLabelText(/^Nome/i), "Maria");
  await user.type(screen.getByLabelText(/^Cognome/i), "Verdi");
  await user.type(screen.getByLabelText(/Data di nascita/i), "1982-04-15");
  await user.click(screen.getByLabelText("Donna"));
  await user.type(screen.getByLabelText(/^Email/i), "maria.verdi@example.org");
  await user.type(screen.getByLabelText(/^Telefono/i), "+39 000 1234567");
  await user.type(screen.getByLabelText(/^Password/i), "sicura-password-2026");
  await user.click(screen.getByRole("button", { name: /Avanti/i }));

  // Step 2: Zona e spostamenti (keyboard combobox selection)
  await user.click(await screen.findByRole("button", { name: /scelgo solo il comune/i }));
  const cityInput = await screen.findByRole("combobox", { name: /Comune di residenza/i });
  await user.type(cityInput, "Bo");
  await screen.findByRole("option", { name: /Bologna/i });
  await user.keyboard("{Enter}");
  expect(screen.getByText(/Comune selezionato: Bologna/i)).toBeInTheDocument();
  // Assistive tech sends a click alone, without mouse events.
  await user.clear(cityInput);
  await user.type(cityInput, "Bo");
  expect(screen.queryByText(/Comune selezionato/i)).not.toBeInTheDocument();
  fireEvent.click(await screen.findByRole("option", { name: /Bologna/i }));
  expect(screen.getByText(/Comune selezionato: Bologna/i)).toBeInTheDocument();

  const distanceInput = screen.getByLabelText(/Raggio massimo di spostamento/i);
  await user.clear(distanceInput);
  await user.type(distanceInput, "25");
  await user.click(screen.getByLabelText(/Ho la patente di guida/i));
  await user.click(screen.getByRole("button", { name: /Avanti/i }));

  // Step 3: Lingue
  await screen.findByRole("heading", { name: /Lingue parlate/i });
  await user.selectOptions(screen.getByLabelText(/^Lingua/i), "it");
  await user.selectOptions(screen.getByLabelText(/^Livello/i), "fluent");
  await user.click(screen.getByRole("button", { name: /Avanti/i }));

  // Step 4: Competenze
  await screen.findByRole("heading", { name: /Competenze ed esperienza/i });
  await user.click(await screen.findByLabelText("Igiene e cura della persona"));
  const yearsInput = screen.getByLabelText(/Anni di esperienza — Igiene e cura della persona/i);
  await user.clear(yearsInput);
  await user.type(yearsInput, "5");
  await user.click(screen.getByRole("button", { name: /Avanti/i }));

  // Step 5: Qualifiche (add one qualification)
  await screen.findByRole("heading", { name: /Qualifiche e attestati/i });
  await user.click(screen.getByRole("button", { name: /Aggiungi una qualifica/i }));
  await user.selectOptions(screen.getByLabelText(/Tipo di qualifica/i), "oss");
  await user.type(screen.getByLabelText(/Ente di rilascio/i), "Regione Emilia-Romagna");
  await user.type(screen.getByLabelText(/Data di rilascio/i), "2020-06-15");
  await user.click(screen.getByRole("button", { name: /Avanti/i }));

  // Step 6: Disponibilità
  await screen.findByRole("heading", { name: /Quando puoi lavorare/i });
  await user.click(screen.getByLabelText("Di giorno"));
  await user.click(screen.getByLabelText("Lunedì"));
  await user.click(screen.getByLabelText("Martedì"));
  expect(screen.getByLabelText(/Orario di inizio/i)).toHaveValue("08:00");
  await user.selectOptions(screen.getByLabelText(/Orario di fine/i), "16:30");
  fireEvent.change(screen.getByLabelText(/Disponibile dal/i), { target: { value: "2027-01-10" } });
  await user.click(screen.getByRole("button", { name: /Avanti/i }));

  // Step 7: Abitudini, presentazione e privacy
  await screen.findByRole("heading", { name: /Abitudini, presentazione e privacy/i });
  await user.click(screen.getByRole("button", { name: "mediterranea" }));
  // Typed but not added with the button: "Avanti" must not lose it.
  await user.type(screen.getByLabelText(/Stili di cucina che sai preparare/i), "siciliana");
  await user.click(screen.getByLabelText("Povera di sale"));
  await user.type(
    screen.getByLabelText(/Presentazione libera/i),
    "Esperienza pluriennale con anziani.",
  );
  // The notice she declares to have read is on the page and tied to the checkbox.
  const privacy = screen.getByLabelText(/informativa sulla privacy/i);
  expect(privacy).toHaveAccessibleDescription(/intelligenza artificiale.*cancelliamo i dati/i);
  await user.click(privacy);
  await user.click(screen.getByRole("button", { name: /Avanti/i }));

  // Step 8: Riepilogo
  await screen.findByRole("heading", { name: /Riepilogo e invio/i });
}

function openAtAvailability(row: Record<string, unknown> = {}) {
  window.sessionStorage.setItem(
    CAREGIVER_DRAFT_STORAGE_KEY,
    JSON.stringify({ step: 6, state: { availabilities: [row] } }),
  );
  return render(<CaregiverApplicationForm />);
}

afterEach(() => {
  cleanup();
  window.sessionStorage.clear();
  vi.unstubAllGlobals();
});

describe("CaregiverApplicationForm", () => {
  it("completes all 8 steps, posts a valid CaregiverApplicationIn payload, and shows interview confirmation", async () => {
    const user = userEvent.setup();
    let postedPayload: CaregiverApplicationIn | null = null;

    const fetchMock = createFetchMock((body) => {
      postedPayload = body;
      return jsonResponse(
        {
          id: "00000000-0000-0000-0000-000000000101",
          first_name: body.first_name,
          last_name: body.last_name,
          municipality_code: body.municipality_code,
          status: "candidate",
          created_at: "2026-12-16T18:00:00Z",
        },
        201,
      );
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<CaregiverApplicationForm />);

    // Confirm no forbidden fields (nationality, religion, ethnicity) appear in the UI.
    expect(screen.queryByText(/nazionalità|cittadinanza|religione|etnia/i)).not.toBeInTheDocument();

    await completeSteps1To7(user);

    // Summary displays entered information without leaking password.
    expect(screen.getByText("Maria Verdi")).toBeInTheDocument();
    expect(screen.getByText(/Bologna \(BO\)/i)).toBeInTheDocument();
    expect(screen.queryByText("sicura-password-2026")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Invia candidatura/i }));

    expect(await screen.findByText(/Ti contatteremo per un colloquio/i)).toBeInTheDocument();
    // There is no caregiver area yet: do not send her to the staff login.
    expect(screen.queryByRole("link", { name: /accesso/i })).not.toBeInTheDocument();

    expect(postedPayload).toEqual({
      first_name: "Maria",
      last_name: "Verdi",
      birth_date: "1982-04-15",
      gender: "female",
      email: "maria.verdi@example.org",
      phone: "+39 000 1234567",
      password: "sicura-password-2026",
      municipality_code: "037006",
      address: null,
      max_distance_km: 25,
      has_driving_license: true,
      has_car: false,
      ok_with_pets: true,
      smoker: false,
      cooking_styles: ["mediterranea", "siciliana"],
      diets_handled: ["low_salt"],
      bio: "Esperienza pluriennale con anziani.",
      languages: [{ language: "it", level: "fluent" }],
      skills: [{ skill: "personal_care", years_experience: 5 }],
      qualifications: [
        {
          type: "oss",
          title: null,
          issuer: "Regione Emilia-Romagna",
          issued_on: "2020-06-15",
          expires_on: null,
        },
      ],
      availabilities: [
        {
          type: "day",
          schedule: { weekdays: [1, 2], start_time: "08:00", end_time: "16:30" },
          period: { start: "2027-01-10", end: null },
          min_weeks: null,
          max_weeks: null,
        },
      ],
      privacy_accepted: true,
    });
  });

  it("blocks 'Avanti' on every invalid step and preserves entered data when going 'Indietro'", async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      "fetch",
      createFetchMock(() => jsonResponse({}, 201)),
    );

    render(<CaregiverApplicationForm />);

    // Step 1 blocked while empty
    await user.click(screen.getByRole("button", { name: /Avanti/i }));
    expect(screen.getByRole("heading", { name: /Dati personali/i })).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent(/Controlla i campi evidenziati/i);
    expect(screen.getByLabelText(/^Nome/i)).toHaveAttribute("aria-invalid", "true");

    // Fill Step 1 and advance
    await user.type(screen.getByLabelText(/^Nome/i), "Lucia");
    await user.type(screen.getByLabelText(/^Cognome/i), "Bianchi");
    await user.type(screen.getByLabelText(/Data di nascita/i), "1985-02-10");
    await user.click(screen.getByLabelText("Donna"));
    await user.type(screen.getByLabelText(/^Email/i), "lucia.bianchi@example.org");
    await user.type(screen.getByLabelText(/^Telefono/i), "+39 000 7654321");
    await user.type(screen.getByLabelText(/^Password/i), "password-molto-sicura");
    await user.click(screen.getByRole("button", { name: /Avanti/i }));

    // Step 2 blocked without municipality
    await screen.findByRole("heading", { name: /Dove vivi e quanto ti sposti/i });
    await user.click(screen.getByRole("button", { name: /Avanti/i }));
    expect(screen.getByRole("heading", { name: /Dove vivi/i })).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: /Indirizzo di casa/i })).toHaveAttribute(
      "aria-invalid",
      "true",
    );

    // Go back to Step 1 and verify data is preserved
    await user.click(screen.getByRole("button", { name: /Indietro/i }));
    expect(screen.getByLabelText(/^Nome/i)).toHaveValue("Lucia");
    expect(screen.getByLabelText(/^Email/i)).toHaveValue("lucia.bianchi@example.org");
    expect(screen.getByLabelText(/^Password/i)).toHaveValue("password-molto-sicura");
    await user.click(screen.getByRole("button", { name: /Avanti/i }));

    // Fill Step 2 and advance
    await user.click(await screen.findByRole("button", { name: /scelgo solo il comune/i }));
    const cityInput = await screen.findByRole("combobox", { name: /Comune di residenza/i });
    await user.type(cityInput, "Bo");
    await user.click(await screen.findByRole("option", { name: /Bologna/i }));
    await user.click(screen.getByRole("button", { name: /Avanti/i }));

    // Step 3 blocked without language/level
    await screen.findByRole("heading", { name: /Lingue parlate/i });
    await user.click(screen.getByRole("button", { name: /Avanti/i }));
    expect(screen.getByRole("heading", { name: /Lingue parlate/i })).toBeInTheDocument();
    expect(screen.getByLabelText(/^Lingua/i)).toHaveAttribute("aria-invalid", "true");

    await user.selectOptions(screen.getByLabelText(/^Lingua/i), "it");
    await user.selectOptions(screen.getByLabelText(/^Livello/i), "native");
    await user.click(screen.getByRole("button", { name: /Avanti/i }));

    // Step 4 blocked if a checked skill has invalid years
    await screen.findByRole("heading", { name: /Competenze ed esperienza/i });
    await user.click(await screen.findByLabelText("Demenza / Alzheimer"));
    const yearsInput = screen.getByLabelText(/Anni di esperienza — Demenza/i);
    await user.clear(yearsInput);
    await user.type(yearsInput, "99");
    await user.click(screen.getByRole("button", { name: /Avanti/i }));
    expect(screen.getByRole("heading", { name: /Competenze/i })).toBeInTheDocument();
    expect(yearsInput).toHaveAttribute("aria-invalid", "true");

    await user.clear(yearsInput);
    await user.type(yearsInput, "4");
    await user.click(screen.getByRole("button", { name: /Avanti/i }));

    // Step 5 blocked if an added qualification is incomplete
    await screen.findByRole("heading", { name: /Qualifiche e attestati/i });
    await user.click(screen.getByRole("button", { name: /Aggiungi una qualifica/i }));
    await user.click(screen.getByRole("button", { name: /Avanti/i }));
    expect(screen.getByRole("heading", { name: /Qualifiche/i })).toBeInTheDocument();
    expect(screen.getByLabelText(/Ente di rilascio/i)).toHaveAttribute("aria-invalid", "true");

    // Remove optional qualification and advance
    await user.click(screen.getByRole("button", { name: /Rimuovi qualifica 1/i }));
    await user.click(screen.getByRole("button", { name: /Avanti/i }));

    // Step 6 blocked until availability is valid
    await screen.findByRole("heading", { name: /Quando puoi lavorare/i });
    await user.click(screen.getByRole("button", { name: /Avanti/i }));
    expect(screen.getByRole("heading", { name: /Quando puoi lavorare/i })).toBeInTheDocument();

    await user.click(screen.getByLabelText(/^Convivenza/i));
    await user.click(screen.getByRole("button", { name: /Tutti i giorni/i }));
    fireEvent.change(screen.getByLabelText(/Disponibile dal/i), {
      target: { value: "2027-02-01" },
    });
    await user.click(screen.getByRole("button", { name: /Avanti/i }));

    // Step 7 blocked until privacy accepted
    await screen.findByRole("heading", { name: /Abitudini, presentazione e privacy/i });
    await user.click(screen.getByRole("button", { name: /Avanti/i }));
    expect(screen.getByRole("heading", { name: /Abitudini/i })).toBeInTheDocument();
    expect(screen.getByLabelText(/informativa sulla privacy/i)).toHaveAttribute(
      "aria-invalid",
      "true",
    );

    // Go back to Step 6 and confirm availability is still preserved
    await user.click(screen.getByRole("button", { name: /Indietro/i }));
    expect(screen.getByLabelText(/^Convivenza/i)).toBeChecked();
    expect(screen.getByLabelText(/Disponibile dal/i)).toHaveValue("2027-02-01");
  });

  it("shows a clear Italian message on 409 (email already registered) and lets the user fix and resubmit", async () => {
    const user = userEvent.setup();
    let attempt = 0;

    const fetchMock = createFetchMock((body) => {
      attempt += 1;
      if (attempt === 1) {
        return jsonResponse({ detail: "email already registered" }, 409);
      }
      return jsonResponse(
        {
          id: "00000000-0000-0000-0000-000000000102",
          first_name: body.first_name,
          last_name: body.last_name,
          municipality_code: body.municipality_code,
          status: "candidate",
          created_at: "2026-12-16T18:05:00Z",
        },
        201,
      );
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<CaregiverApplicationForm />);
    await completeSteps1To7(user);

    await user.click(screen.getByRole("button", { name: /Invia candidatura/i }));

    // Jumps back to Step 1 with clear Italian message both in alert and next to Email.
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Questo indirizzo email è già registrato.");
    const emailInput = screen.getByLabelText(/^Email/i);
    expect(emailInput).toHaveAttribute("aria-invalid", "true");
    expect(document.getElementById("email-error")).toHaveTextContent(
      "Questo indirizzo email è già registrato.",
    );

    // Update email, step through to Step 8 (data preserved), and resubmit successfully.
    await user.clear(emailInput);
    await user.type(emailInput, "maria.nuova@example.org");
    for (let i = 1; i <= 7; i += 1) {
      await user.click(screen.getByRole("button", { name: /Avanti/i }));
    }
    await screen.findByRole("heading", { name: /Riepilogo e invio/i });
    await user.click(screen.getByRole("button", { name: /Invia candidatura/i }));

    expect(await screen.findByText(/Ti contatteremo per un colloquio/i)).toBeInTheDocument();
  });

  it("displays server 422 validation errors next to the corresponding fields", async () => {
    const user = userEvent.setup();
    const fetchMock = createFetchMock(() =>
      jsonResponse(
        {
          detail: [
            {
              loc: ["body", "availabilities", 0, "schedule", "end_time"],
              msg: "invalid value",
              type: "time_parsing",
            },
          ],
        },
        422,
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    render(<CaregiverApplicationForm />);
    await completeSteps1To7(user);

    await user.click(screen.getByRole("button", { name: /Invia candidatura/i }));

    await screen.findByRole("heading", { name: /Quando puoi lavorare/i });
    const endTimeInput = screen.getByLabelText(/Orario di fine/i);
    expect(endTimeInput).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("Inserisci un orario valido.", { selector: "p" })).toBeInTheDocument();
  });

  it("needs only the type and the days: hours and start date are already there", async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      "fetch",
      createFetchMock(() => jsonResponse({}, 500)),
    );
    openAtAvailability();
    expect(screen.getByText("Scegli quando puoi lavorare.")).toBeInTheDocument();
    await user.click(screen.getByLabelText("Di notte"));
    await user.click(screen.getByRole("button", { name: "Da lunedì a venerdì" }));
    expect(
      screen.getByText(
        /^Di notte, lunedì, martedì, mercoledì, giovedì, venerdì\. Dalle 22:00 alle 06:00 del giorno dopo: 8 ore\. Dal /,
      ),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Disponibile dal")).toHaveValue(getRomeTodayIso());
    await user.click(screen.getByRole("button", { name: "Avanti" }));
    expect(screen.getByRole("heading", { name: /Abitudini/ })).toBeInTheDocument();
  });

  it("fills the empty hours of an old draft and opens the optional fields on an error", async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      "fetch",
      createFetchMock(() => jsonResponse({}, 500)),
    );
    openAtAvailability({ type: "hourly", weekdays: [1], start_time: "", end_time: "", start: "" });
    expect(screen.getByLabelText("Orario di inizio")).toHaveValue("09:00");
    expect(screen.getByLabelText("Disponibile dal")).toHaveValue(getRomeTodayIso());
    const toggle = screen.getByRole("button", { name: /Data di fine e durata/ });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    await user.click(toggle);
    await user.type(screen.getByLabelText("Durata minima in settimane"), "0");
    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    await user.click(screen.getByRole("button", { name: "Avanti" }));
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByLabelText("Durata minima in settimane")).toBeVisible();
  });

  it("prevents duplicate concurrent submissions while a POST is in flight", async () => {
    const user = userEvent.setup();
    let resolvePost!: (res: Response) => void;
    let postCount = 0;

    const fetchMock = createFetchMock(() => {
      postCount += 1;
      return new Promise<Response>((resolve) => {
        resolvePost = resolve;
      });
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<CaregiverApplicationForm />);
    await completeSteps1To7(user);

    const submitBtn = screen.getByRole("button", { name: /Invia candidatura/i });
    const form = submitBtn.closest("form")!;
    fireEvent.submit(form);
    fireEvent.submit(form);
    await waitFor(() => {
      expect(submitBtn).toBeDisabled();
    });
    expect(postCount).toBe(1);

    resolvePost(
      jsonResponse(
        {
          id: "00000000-0000-0000-0000-000000000103",
          first_name: "Maria",
          last_name: "Verdi",
          municipality_code: "037006",
          status: "candidate",
          created_at: "2026-12-16T18:10:00Z",
        },
        201,
      ),
    );

    await waitFor(() => {
      expect(screen.getByText(/Ti contatteremo per un colloquio/i)).toBeInTheDocument();
    });
  });

  it("maps service-level 422 errors and 429 rate limits to Italian messages without losing data", async () => {
    const user = userEvent.setup();
    let attempt = 0;
    const fetchMock = createFetchMock(() => {
      attempt += 1;
      if (attempt === 1) {
        return jsonResponse({ detail: "Too many applications, please try again later" }, 429);
      }
      return jsonResponse({ detail: "unknown municipality_code" }, 422);
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<CaregiverApplicationForm />);
    await completeSteps1To7(user);

    // 429 stays on Step 8 with Italian rate-limit message and keeps data intact.
    await user.click(screen.getByRole("button", { name: /Invia candidatura/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Troppi tentativi/i);
    expect(screen.getByText("Maria Verdi")).toBeInTheDocument();

    // Service-level 422 string jumps to Step 2 and marks Municipality invalid in Italian.
    await user.click(screen.getByRole("button", { name: /Invia candidatura/i }));
    await screen.findByRole("heading", { name: /Dove vivi e quanto ti sposti/i });
    expect(screen.getByRole("combobox", { name: /Comune di residenza/i })).toHaveAttribute(
      "aria-invalid",
      "true",
    );
    expect(document.getElementById("municipality-input-error")).toHaveTextContent(
      "Il comune selezionato non è valido.",
    );
  });

  it("passes automated axe-core accessibility checks on the rendered form and summary", async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      "fetch",
      createFetchMock((body) =>
        jsonResponse(
          {
            id: "00000000-0000-0000-0000-000000000104",
            first_name: body.first_name,
            last_name: body.last_name,
            municipality_code: body.municipality_code,
            status: "candidate",
            created_at: "2026-12-16T18:15:00Z",
          },
          201,
        ),
      ),
    );
    const { container } = render(
      <main>
        <CaregiverApplicationForm />
      </main>,
    );

    const axeOptions = {
      rules: {
        // jsdom does not compute CSS styles for color-contrast.
        "color-contrast": { enabled: false },
      },
    };

    // Step 1
    expect((await axe.run(container, axeOptions)).violations).toEqual([]);

    // Walk through to Step 8 summary and audit Step 8 + confirmation screen too.
    await completeSteps1To7(user);
    expect((await axe.run(container, axeOptions)).violations).toEqual([]);

    await user.click(screen.getByRole("button", { name: /Invia candidatura/i }));
    await screen.findByText(/Ti contatteremo per un colloquio/i);
    expect((await axe.run(container, axeOptions)).violations).toEqual([]);
  });

  it("keeps the answers across a reload, but never stores the password", async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      "fetch",
      createFetchMock(() => jsonResponse({}, 500)),
    );
    const first = render(<CaregiverApplicationForm />);
    expect(window.sessionStorage).toHaveLength(0);
    await completeSteps1To7(user);
    first.unmount();
    const stored = JSON.stringify({ ...window.sessionStorage });
    expect(stored).toContain("Maria");
    expect(stored).not.toContain("Password");

    render(<CaregiverApplicationForm />);
    expect(screen.getByText(/Abbiamo conservato le tue risposte/)).toBeInTheDocument();
    expect(screen.getByText("Passo 8 di 8: Riepilogo")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Modifica dati personali" }));
    expect(screen.getByLabelText(/^Nome/i)).toHaveValue("Maria");
    expect(screen.getByLabelText(/^Password/i, { selector: "input" })).toHaveValue("");

    await user.click(screen.getByRole("button", { name: "Cancella tutto e ricomincia" }));
    expect(screen.getByLabelText(/^Nome/i)).toHaveValue("");
    expect(window.sessionStorage).toHaveLength(0);
  });
});

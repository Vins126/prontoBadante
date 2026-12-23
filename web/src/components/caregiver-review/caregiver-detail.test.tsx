// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";

import { CaregiverDetail } from "./caregiver-detail";
import type { Caregiver } from "./labels";

const id = "11111111-1111-1111-1111-111111111111";
const path = "/caregivers/" + id;
const qualification = {
  id: "22222222-2222-2222-2222-222222222222",
  type: "first_aid",
  issuer: "Ente demo",
  issued_on: "2025-01-03",
  verified_at: null,
  allows_activation: false,
  document: null,
  accepts_document: true,
} as const;
const profile: Caregiver = {
  id,
  first_name: "Anna",
  last_name: "Demo",
  birth_date: "1980-04-04",
  gender: "female",
  email: "anna@example.org",
  phone: "+39 000 111111",
  status: "candidate",
  created_at: "2026-01-01T10:00:00Z",
  municipality_code: "037006",
  municipality_name: "Bologna",
  address: null,
  max_distance_km: 15,
  ccnl_level: null,
  review_note: null,
  skills_changed_at: null,
  has_car: false,
  has_driving_license: true,
  smoker: false,
  ok_with_pets: true,
  cooking_styles: ["Locale"],
  diets_handled: ["low_salt"],
  bio: "<b>Presentazione</b>",
  skills: [{ skill: "mobility", years_experience: 1 }],
  languages: [{ language: "it", level: "native" }],
  qualifications: [
    qualification,
    {
      ...qualification,
      id: "33333333-3333-3333-3333-333333333333",
      type: "oss",
      document: {
        content_type: "application/pdf",
        size_bytes: 9,
        uploaded_at: "2026-01-04T10:00:00Z",
      },
      verified_at: "2026-01-05T10:00:00Z",
      allows_activation: true,
    },
  ],
  commitments: [],
  availabilities: [
    {
      id: "a",
      type: "day",
      schedule: { weekdays: [1, 2, 3], start_time: "09:00", end_time: "12:00" },
      period: { start: "2026-11-02" },
      min_weeks: 2,
    },
  ],
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const button = (name: string) => screen.getByRole("button", { name });
const confirm = () => button("Conferma decisione");

it.each(["", "  ", undefined])("keeps the code hidden for municipality name %j", async (name) => {
  vi.stubGlobal("fetch", async () => Response.json({ ...profile, municipality_name: name }));
  render(<CaregiverDetail id={id} />);
  expect(await screen.findByText("Comune: Non disponibile · Raggio di 15 km")).toBeVisible();
  expect(screen.getByRole("main")).not.toHaveTextContent(/ISTAT|037006/);
});

it("shows the full profile, verifies only pending qualifications once and keeps the draft", async () => {
  const user = userEvent.setup();
  const pending = Promise.withResolvers<Response>();
  const fetcher = vi
    .fn<(req: Request) => Promise<Response>>()
    .mockResolvedValueOnce(Response.json(profile))
    .mockReturnValueOnce(pending.promise);
  vi.stubGlobal("fetch", fetcher);
  render(<CaregiverDetail id={id} />);
  expect(screen.getByRole("status")).toHaveTextContent("Caricamento profilo");
  await screen.findByText("Anna Demo");
  expect(screen.getByText("Comune: Bologna · Raggio di 15 km")).toBeVisible();
  expect(screen.getByRole("main")).not.toHaveTextContent(/ISTAT|037006/);
  for (const text of [
    profile.bio!,
    profile.email,
    profile.phone,
    "Mobilizzazione e trasferimenti",
    "1 anno",
    "Italiano (Madrelingua)",
    "Lun–Mer",
    "09:00 – 12:00",
    "2 novembre 2026",
    "Settimane minime: 2",
    "Auto propria: no",
    "Povera di sale",
    "Ente demo",
    "Verificata il 5 gennaio 2026",
  ]) {
    expect(screen.getByRole("main")).toHaveTextContent(text);
  }
  expect(
    screen.getAllByRole("link").map((link) => new URL((link as HTMLAnchorElement).href).pathname),
  ).toEqual([
    "/operatore/badanti",
    `${path}/qualifications/${profile.qualifications[1].id}/document`,
  ]);
  await user.click(button("Approva"));
  await user.type(screen.getByRole("textbox"), "Nota");
  const verify = screen.getByRole("button", { name: /^Verifica/ });
  await user.dblClick(verify);
  expect(verify).toBeDisabled();
  expect(fetcher).toHaveBeenCalledTimes(2);
  const request = fetcher.mock.calls[1][0];
  expect(request.method).toBe("POST");
  expect(new URL(request.url).pathname).toBe(
    path + "/qualifications/" + qualification.id + "/verify",
  );
  pending.resolve(Response.json({ ...qualification, verified_at: "2026-01-06T10:00:00Z" }));
  expect(await screen.findByText("Verificata il 6 gennaio 2026")).toBeVisible();
  expect(screen.queryByRole("button", { name: /^Verifica/ })).toBeNull();
  expect(screen.getByRole("textbox")).toHaveValue("Nota");
});

it("requires a CCNL level for each activation and supports the whole keyboard review cycle", async () => {
  const user = userEvent.setup();
  const bodies: unknown[] = [];
  let current = profile;
  vi.stubGlobal("fetch", async (req: Request) => {
    const url = new URL(req.url);
    if (req.method === "GET" && url.pathname === path) return Response.json(current);
    if (req.method !== "POST" || url.pathname !== path + "/review")
      return Response.json({}, { status: 404 });
    const body = await req.json();
    bodies.push(body);
    current = {
      ...current,
      status: body.decision,
      ccnl_level: body.ccnl_level ?? current.ccnl_level,
      review_note: body.note,
    };
    return Response.json(current);
  });
  render(<CaregiverDetail id={id} />);
  for (const [label, level, status] of [
    ["Approva", "CS", "Attiva"],
    ["Sospendi", "", "Sospesa"],
    ["Riattiva", "DS", "Attiva"],
  ]) {
    const action = await screen.findByRole("button", { name: label });
    action.focus();
    await user.keyboard("{Enter}");
    if (level) {
      expect(confirm()).toBeDisabled();
      await user.selectOptions(screen.getByRole("combobox", { name: /Livello CCNL/ }), level);
    } else {
      expect(screen.queryByRole("combobox")).toBeNull();
    }
    await user.type(screen.getByRole("textbox"), " controllato ");
    await user.tab();
    expect(confirm()).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(await screen.findByText(status)).toBeVisible();
    expect(screen.getByText("Decisione salvata.")).toHaveFocus();
    expect(screen.getByText(/Ultima nota/).parentElement).toHaveTextContent("controllato");
  }
  expect(bodies).toEqual([
    { decision: "active", ccnl_level: "CS", note: "controllato" },
    { decision: "suspended", note: "controllato" },
    { decision: "active", ccnl_level: "DS", note: "controllato" },
  ]);
});

it("blocks invalid notes, omits the level on rejection, prevents repeated writes and reloads on 409", async () => {
  const user = userEvent.setup();
  const pending = Promise.withResolvers<Response>();
  const fetcher = vi
    .fn<(req: Request) => Promise<Response>>()
    .mockResolvedValueOnce(Response.json(profile))
    .mockReturnValueOnce(pending.promise)
    .mockResolvedValueOnce(Response.json({ ...profile, status: "active", ccnl_level: "DS" }));
  vi.stubGlobal("fetch", fetcher);
  render(<CaregiverDetail id={id} />);
  await user.click(await screen.findByRole("button", { name: "Approva" }));
  await user.selectOptions(screen.getByRole("combobox"), "CS");
  await user.click(button("Rifiuta"));
  const note = screen.getByRole("textbox");
  for (const value of ["a\0b", "a".repeat(2001)]) {
    fireEvent.change(note, { target: { value } });
    expect(confirm()).toBeDisabled();
  }
  fireEvent.change(note, { target: { value: "  " } });
  await user.dblClick(confirm());
  expect(fetcher).toHaveBeenCalledTimes(2);
  expect(await fetcher.mock.calls[1][0].json()).toEqual({ decision: "rejected" });
  pending.resolve(Response.json({ detail: "cannot move caregiver" }, { status: 409 }));
  expect(await screen.findByText(/Lo stato è cambiato/)).toBeVisible();
  expect(button("Sospendi")).toBeEnabled();
  expect(screen.queryByText("Rifiuta")).toBeNull();
  expect(fetcher.mock.calls[2][0].method).toBe("GET");
});

it("shows a safe Italian 422, keeping contacts out of URLs, errors and console", async () => {
  const user = userEvent.setup();
  const logs = (["log", "warn", "error", "info", "debug"] as const).map((method) =>
    vi.spyOn(console, method),
  );
  const fetcher = vi
    .fn<(req: Request) => Promise<Response>>()
    .mockResolvedValueOnce(Response.json(profile))
    .mockResolvedValueOnce(
      Response.json(
        {
          detail: [
            {
              loc: ["body", "note"],
              type: "value_error",
              msg: profile.phone,
              input: profile.email,
            },
          ],
        },
        { status: 422 },
      ),
    );
  vi.stubGlobal("fetch", fetcher);
  render(<CaregiverDetail id={id} />);
  await user.click(await screen.findByRole("button", { name: "Rifiuta" }));
  await user.type(screen.getByRole("textbox"), profile.phone);
  await user.click(confirm());
  expect(await screen.findByRole("alert")).toHaveTextContent("Note: Valore non valido.");
  expect(confirm()).toBeEnabled();
  const output = JSON.stringify([
    screen.getByRole("alert").textContent,
    location.href,
    fetcher.mock.calls.map(([r]) => decodeURIComponent(r.url)),
    logs.map((log) => log.mock.calls),
  ]);
  expect(output).not.toContain(profile.phone);
  expect(output).not.toContain(profile.email);
});

it("explains why a caregiver without a valid title cannot be approved, until one is verified", async () => {
  const user = userEvent.setup();
  const oss = { ...qualification, type: "oss" } as const;
  vi.stubGlobal("fetch", async (req: Request) =>
    req.method === "GET"
      ? Response.json({ ...profile, qualifications: [oss] })
      : Response.json({ ...oss, verified_at: "2026-01-06T10:00:00Z", allows_activation: true }),
  );
  render(<CaregiverDetail id={id} />);
  const approve = await screen.findByRole("button", { name: "Approva" });
  expect(approve).toBeDisabled();
  expect(approve).toHaveAccessibleDescription(/almeno una qualifica principale/);
  await user.click(button("Rifiuta"));
  await user.type(screen.getByRole("textbox"), "Bozza");
  await user.click(screen.getByRole("button", { name: /^Verifica/ }));
  expect(await screen.findByText("Verificata il 6 gennaio 2026")).toBeVisible();
  expect(approve).toBeEnabled();
  expect(screen.queryByText(/almeno una qualifica principale/)).toBeNull();
  expect(screen.getByRole("textbox")).toHaveValue("Bozza");
});

it("makes the approval the main action until another decision is picked", async () => {
  const user = userEvent.setup();
  vi.stubGlobal("fetch", async () => Response.json(profile));
  render(<CaregiverDetail id={id} />);
  const approve = await screen.findByRole("button", { name: "Approva" });
  expect(approve).toHaveAttribute("data-variant", "default");
  expect(button("Rifiuta")).toHaveAttribute("data-variant", "outline");
  expect(approve).toHaveAttribute("aria-pressed", "false");

  await user.click(button("Rifiuta"));
  expect(button("Rifiuta")).toHaveAttribute("data-variant", "default");
  expect(approve).toHaveAttribute("data-variant", "outline");
});

it("shows the certification reason when the API refuses the approval", async () => {
  const user = userEvent.setup();
  vi.stubGlobal("fetch", async (req: Request) =>
    req.method === "GET"
      ? Response.json(profile)
      : Response.json(
          { detail: "caregiver has no main qualification that is verified and not expired" },
          { status: 409 },
        ),
  );
  render(<CaregiverDetail id={id} />);
  await user.click(await screen.findByRole("button", { name: "Approva" }));
  await user.selectOptions(screen.getByRole("combobox"), "CS");
  await user.click(confirm());
  expect(await screen.findByText(/qualifica principale verificata e non scaduta/)).toBeVisible();
});

it.each(["busy", "rejected"])(
  "offers no review for %s and handles empty sections",
  async (status) => {
    vi.stubGlobal("fetch", async () =>
      Response.json({
        ...profile,
        status,
        qualifications: [],
        skills: [],
        availabilities: [],
        languages: [],
        bio: null,
      }),
    );
    render(<CaregiverDetail id={id} />);
    await screen.findByText("Nessuna qualifica indicata.");
    expect(screen.getByText("Nessuna competenza indicata.")).toBeVisible();
    // Contacts can always be corrected; nothing else can be done.
    expect(screen.getAllByRole("button")).toEqual([button("Modifica contatti e raggio")]);
  },
);

it("lists the hours already given to a family", async () => {
  vi.stubGlobal("fetch", async () =>
    Response.json({
      ...profile,
      status: "active",
      commitments: [
        {
          care_type: "night",
          schedule: { weekdays: [5], start_time: "21:00:00", end_time: "07:00:00" },
          period: { start: "2027-01-08", end: "2027-03-05" },
        },
      ],
    }),
  );
  render(<CaregiverDetail id={id} />);
  await screen.findByRole("heading", { name: "Impegni in corso" });
  expect(document.body).toHaveTextContent("Ven 21:00 – 07:00 · dal 8 gennaio 2027 al 5 marzo 2027");
});

it("reports forbidden access, retries, and distinguishes an unknown id", async () => {
  const user = userEvent.setup();
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockResolvedValueOnce(Response.json({}, { status: 403 }))
      .mockResolvedValueOnce(Response.json({}, { status: 404 })),
  );
  render(<CaregiverDetail id={id} />);
  expect(await screen.findByRole("alert")).toHaveTextContent("Non hai i permessi");
  await user.click(button("Riprova"));
  expect(await screen.findByRole("alert")).toHaveTextContent("Profilo badante non trovato.");
  expect(screen.queryByRole("button")).toBeNull();
});

it.each(["", "me", "bad\0id", profile.email, "x".repeat(100)])(
  "rejects malformed profile paths locally (%#)",
  (value) => {
    const fetcher = vi.fn();
    vi.stubGlobal("fetch", fetcher);
    render(<CaregiverDetail id={value} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Profilo badante non trovato.");
    expect(fetcher).not.toHaveBeenCalled();
  },
);

it("changes contacts and distance, keeping the saved address", async () => {
  const user = userEvent.setup();
  const address = { street: "Via Prova", house_number: "1", lat: 44.5, lon: 11.3 };
  let refused = true;
  const bodies: unknown[] = [];
  vi.stubGlobal("fetch", async (request: Request) => {
    if (request.method === "GET") return Response.json({ ...profile, address });
    expect(new URL(request.url).pathname).toBe(path + "/contacts");
    bodies.push(await request.json());
    if (!refused) return Response.json(profile);
    refused = false;
    return Response.json({ detail: "email already registered" }, { status: 409 });
  });
  render(<CaregiverDetail id={id} />);
  await user.click(await screen.findByRole("button", { name: "Modifica contatti e raggio" }));
  const distance = screen.getByLabelText("Raggio (km)");
  await user.clear(distance);
  await user.type(distance, "301");
  await user.click(button("Salva contatti"));
  expect(screen.getByRole("alert")).toHaveTextContent("da 0 a 300");
  expect(bodies).toEqual([]);
  await user.clear(distance);
  await user.type(distance, "30");
  await user.click(button("Salva contatti"));
  expect(await screen.findByText("Questo indirizzo email è già registrato.")).toBeVisible();
  expect(distance).toHaveValue("30");
  await user.click(button("Salva contatti"));
  expect(await screen.findByText("Contatti e raggio aggiornati.")).toBeVisible();
  expect(bodies[1]).toEqual({
    email: profile.email,
    phone: profile.phone,
    municipality_code: "037006",
    address,
    max_distance_km: 30,
  });
});

it("asks to check the skills changed after the approval", async () => {
  const user = userEvent.setup();
  let changed: string | null = "2026-02-01T10:00:00Z";
  vi.stubGlobal("fetch", async (request: Request) => {
    if (request.method === "POST") {
      expect(new URL(request.url).pathname).toBe(path + "/skills-check");
      changed = null;
    }
    return Response.json({ ...profile, status: "active", skills_changed_at: changed });
  });
  render(<CaregiverDetail id={id} />);
  await user.click(await screen.findByRole("button", { name: "Ho controllato le competenze" }));
  expect(await screen.findByText("Competenze segnate come controllate.")).toBeVisible();
  expect(screen.queryByText(/ha cambiato le competenze/)).toBeNull();
});

// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { OwnProfile } from "./own-profile";
import type { OwnCaregiver } from "./own-profile-state";

const replace = vi.fn();
const router = { replace };
vi.mock("next/navigation", () => ({ useRouter: () => router }));

const profile: OwnCaregiver = {
  id: "11111111-1111-1111-1111-111111111111",
  first_name: "Anna",
  last_name: "Demo",
  birth_date: "1980-04-04",
  gender: "female",
  email: "anna@example.org",
  phone: "+39 000 111111",
  status: "active",
  created_at: "2026-01-01T10:00:00Z",
  municipality_code: "037006",
  municipality_name: "Bologna",
  address: { street: "Via Prova", house_number: "1", postal_code: "40121", lat: 44.5, lon: 11.3 },
  max_distance_km: 15,
  ccnl_level: "CS",
  review_note: null,
  skills_changed_at: null,
  has_car: false,
  has_driving_license: true,
  smoker: false,
  ok_with_pets: true,
  cooking_styles: ["Locale"],
  diets_handled: ["low_salt"],
  bio: "Ciao",
  skills: [{ skill: "mobility", years_experience: 1 }],
  languages: [{ language: "it", level: "native" }],
  qualifications: [
    {
      id: "33333333-3333-3333-3333-333333333333",
      type: "oss",
      issuer: "Ente demo",
      issued_on: "2025-01-03",
      verified_at: "2026-01-05T10:00:00Z",
      allows_activation: true,
      document: null,
      accepts_document: false,
    },
  ],
  commitments: [],
  availabilities: [
    {
      id: "a",
      type: "day",
      schedule: { weekdays: [1, 2], start_time: "09:00:00", end_time: "12:00:00" },
      period: { start: "2026-11-02" },
      min_weeks: 2,
    },
  ],
};

let current: OwnCaregiver;
let role: string;
let signedOut: boolean;
let sent: { method: string; path: string; body: unknown }[];
let refuse: Record<string, Response>;

beforeEach(() => {
  current = profile;
  role = "caregiver";
  signedOut = false;
  sent = [];
  refuse = {};
  vi.stubGlobal("fetch", async (request: Request) => {
    const path = new URL(request.url).pathname;
    if (signedOut) return Response.json({ detail: "Not authenticated" }, { status: 401 });
    if (request.method !== "GET") {
      const text = await request.text();
      sent.push({ method: request.method, path, body: text ? JSON.parse(text) : null });
      const refused = refuse[`${request.method} ${path}`];
      if (refused) return refused.clone();
      if (request.method === "DELETE") return new Response(null, { status: 204 });
      if (path === "/caregivers/me") {
        current = { ...current, ...(JSON.parse(text) as Partial<OwnCaregiver>) };
        return Response.json(current);
      }
      return Response.json({});
    }
    if (path === "/auth/me") return Response.json({ id: "u1", role, full_name: "Anna Demo" });
    if (path === "/caregivers/me") return Response.json(current);
    if (path === "/reference/municipalities") {
      return Response.json([
        { istat_code: "037006", name: "Bologna", province: "BO", cap: "40121" },
      ]);
    }
    if (path === "/reference/skills") {
      return Response.json([
        { code: "mobility", label_it: "Mobilizzazione", kind: "activity" },
        { code: "nutrition", label_it: "Alimentazione", kind: "activity" },
      ]);
    }
    return Response.json({}, { status: 404 });
  });
});

afterEach(() => {
  cleanup();
  window.sessionStorage.clear();
  replace.mockClear();
  vi.unstubAllGlobals();
});

const open = async (name: RegExp) => {
  const user = userEvent.setup();
  render(<OwnProfile />);
  await user.click(await screen.findByRole("button", { name }));
  return user;
};

it("shows the status and the whole profile", async () => {
  render(<OwnProfile />);
  await screen.findByRole("heading", { name: "Il mio profilo" });
  for (const text of ["Attivo", "Via Prova 1", "Fino a 15 km", "anna@example.org", "Verificata"]) {
    expect(document.body).toHaveTextContent(text);
  }
  expect(document.body).not.toHaveTextContent("Per essere proposta serve");
});

it("shows the hours already given to a family, only when there are some", async () => {
  const { unmount } = render(<OwnProfile />);
  await screen.findByRole("heading", { name: "Il mio profilo" });
  expect(screen.queryByRole("heading", { name: "I tuoi impegni" })).toBeNull();
  unmount();
  current = {
    ...profile,
    commitments: [
      {
        care_type: "hourly",
        schedule: { weekdays: [1, 3], start_time: "09:00:00", end_time: "12:00:00" },
        period: { start: "2027-01-11", end: null },
      },
    ],
  };
  render(<OwnProfile />);
  await screen.findByRole("heading", { name: "I tuoi impegni" });
  expect(document.body).toHaveTextContent("Lun, Mer");
  expect(document.body).toHaveTextContent("09:00 – 12:00 · Dal 11 gennaio 2027");
});

it("saves a section without undoing what changed meanwhile", async () => {
  const user = await open(/Modifica zona/);
  const distance = await screen.findByLabelText(/Raggio massimo/);
  // An operator changes the phone while the page is open.
  current = { ...current, phone: "+39 000 999999" };
  await user.clear(distance);
  await user.type(distance, "40");
  await user.click(screen.getByRole("button", { name: "Salva" }));
  expect(await screen.findByText("Modifiche salvate.")).toBeVisible();
  expect(sent).toHaveLength(1);
  expect(sent[0]).toMatchObject({
    method: "PUT",
    path: "/caregivers/me",
    body: {
      max_distance_km: 40,
      phone: "+39 000 999999",
      address: profile.address,
      bio: "Ciao",
      skills: profile.skills,
    },
  });
  expect(screen.getByText("Fino a 40 km")).toBeVisible();
});

it("does not send invalid values and points to the field", async () => {
  const user = await open(/Modifica telefono/);
  const phone = await screen.findByRole("textbox", { name: /Telefono/ });
  await user.clear(phone);
  await user.type(phone, "abc");
  await user.click(screen.getByRole("button", { name: "Salva" }));
  expect(phone).toHaveFocus();
  expect(phone).toBeInvalid();
  expect(sent).toEqual([]);
});

it("keeps the availability as it was and saves the change", async () => {
  const user = await open(/Modifica disponibilità/);
  await user.click(await screen.findByRole("button", { name: "Salva" }));
  await screen.findByText("Modifiche salvate.");
  expect(sent[0].path).toBe("/caregivers/me/availabilities");
  expect(sent[0].body).toEqual([
    {
      type: "day",
      schedule: { weekdays: [1, 2], start_time: "09:00", end_time: "12:00" },
      period: { start: "2026-11-02", end: null },
      min_weeks: 2,
      max_weeks: null,
    },
  ]);
});

it("adds the cooking style still in the box when saving", async () => {
  const user = await open(/Modifica abitudini/);
  await user.type(await screen.findByRole("textbox", { name: /Stili di cucina/ }), "Siciliana");
  await user.click(screen.getByRole("button", { name: "Salva" }));
  await screen.findByText("Modifiche salvate.");
  expect(sent[0].body).toMatchObject({ cooking_styles: ["Locale", "Siciliana"] });
  expect(screen.queryByText(/informativa sulla privacy/i)).toBeNull();
});

it("keeps what was typed when the session ends and shows it after signing in again", async () => {
  const user = await open(/Modifica abitudini/);
  await user.type(await screen.findByLabelText(/Presentazione/), " a tutti");
  signedOut = true;
  await user.click(screen.getByRole("button", { name: "Salva" }));
  await waitFor(() => expect(replace).toHaveBeenCalledWith("/login?next=/badante"));
  cleanup();
  signedOut = false;
  render(<OwnProfile />);
  expect(await screen.findByLabelText(/Presentazione/)).toHaveValue("Ciao a tutti");
});

it("explains why the only verified qualification stays", async () => {
  const path = `/caregivers/me/qualifications/${profile.qualifications[0].id}`;
  refuse[`DELETE ${path}`] = Response.json(
    { detail: "last verified main qualification: add the new one and have it verified first" },
    { status: 409 },
  );
  const user = await open(/^Togli/);
  expect(sent).toEqual([]);
  await user.click(screen.getByRole("button", { name: "Sì, togli" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(/unica qualifica principale/);
});

const DOCUMENT = "/caregivers/me/qualifications/44444444-4444-4444-4444-444444444444/document";

function withOpenQualification(document: OwnCaregiver["qualifications"][number]["document"]) {
  current = {
    ...profile,
    qualifications: [
      ...profile.qualifications,
      {
        ...profile.qualifications[0],
        id: "44444444-4444-4444-4444-444444444444",
        type: "first_aid",
        verified_at: null,
        allows_activation: false,
        document,
        accepts_document: true,
      },
    ],
  };
}

it("sends the photo of a qualification as it is, and only where it can change", async () => {
  withOpenQualification(null);
  const bodies: Promise<ArrayBuffer>[] = [];
  const usual = globalThis.fetch;
  vi.stubGlobal("fetch", async (request: Request) => {
    if (request.method !== "PUT") return usual(request);
    expect(new URL(request.url).pathname).toBe(DOCUMENT);
    expect(request.headers.get("content-type")).toBe("application/octet-stream");
    bodies.push(request.arrayBuffer());
    withOpenQualification({
      content_type: "image/png",
      size_bytes: 3,
      uploaded_at: "2026-12-23T10:00:00Z",
    });
    return Response.json({});
  });
  const user = await open(/Carica il documento/);
  // The verified one has no button.
  expect(screen.getAllByRole("button", { name: /Carica il documento/ })).toHaveLength(1);
  const png = new File([new Uint8Array([1, 2, 3])], "attestato.png", { type: "image/png" });
  await user.upload(screen.getByLabelText(/^Documento di/), png);

  const link = await screen.findByRole("link", { name: /Apri il documento/ });
  expect(link).toHaveAttribute("href", expect.stringMatching(new RegExp(`${DOCUMENT}$`)));
  expect(screen.getByText("Documento caricato.")).toBeInTheDocument();
  expect(new Uint8Array(await bodies[0])).toEqual(new Uint8Array([1, 2, 3]));

  await user.click(screen.getByRole("button", { name: /Togli il documento/ }));
  await waitFor(() => expect(sent.at(-1)).toMatchObject({ method: "DELETE", path: DOCUMENT }));
});

it("says in Italian why a file is refused, and does not send one too large", async () => {
  withOpenQualification(null);
  refuse[`PUT ${DOCUMENT}`] = Response.json(
    { detail: "document refused by the virus scanner" },
    { status: 422 },
  );
  const user = await open(/Carica il documento/);
  const field = screen.getByLabelText(/^Documento di/);
  await user.upload(field, new File(["1"], "a.pdf", { type: "application/pdf" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(/antivirus ha rifiutato/);

  const large = new File(["1"], "b.pdf", { type: "application/pdf" });
  Object.defineProperty(large, "size", { value: 10 * 1024 * 1024 + 1 });
  const before = sent.length;
  await user.upload(field, large);
  await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent(/supera i 10 MB/));
  expect(sent).toHaveLength(before);
});

it("does not add the same qualification twice when one of two fails", async () => {
  const user = await open(/Aggiungi una qualifica/);
  await user.click(screen.getByRole("button", { name: /Aggiungi una qualifica/ }));
  for (const [index, type] of ["oss", "uni_11766"].entries()) {
    const box = within(screen.getByRole("group", { name: `Qualifica ${index + 1}` }));
    await user.selectOptions(box.getByLabelText(/Tipo di qualifica/), type);
    await user.type(box.getByLabelText(/^Ente/), `Ente ${type}`);
    await user.type(box.getByLabelText(/Data di rilascio/), "2024-01-15");
  }
  const original = globalThis.fetch as unknown as (request: Request) => Promise<Response>;
  let posts = 0;
  vi.stubGlobal("fetch", async (request: Request) => {
    if (request.method === "POST" && ++posts === 2) return Response.json({}, { status: 503 });
    return original(request);
  });
  await user.click(screen.getByRole("button", { name: "Salva" }));
  await screen.findByRole("alert");
  await user.click(screen.getByRole("button", { name: "Salva" }));
  await screen.findByText(/Qualifica aggiunta/);
  expect(sent.map((item) => (item.body as { type: string }).type)).toEqual(["oss", "uni_11766"]);
});

it("sends signed-out visitors to the login and stays closed to staff", async () => {
  signedOut = true;
  render(<OwnProfile />);
  await waitFor(() => expect(replace).toHaveBeenCalledWith("/login?next=/badante"));
  cleanup();
  signedOut = false;
  role = "operator";
  render(<OwnProfile />);
  expect(await screen.findByText(/riservata alle badanti/)).toBeVisible();
});

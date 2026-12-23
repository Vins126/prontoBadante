// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { readFileSync } from "node:fs";
import path from "node:path";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import axe from "axe-core";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { LOCALES } from "@/lib/i18n/context";
import { TEXTS } from "@/lib/i18n/texts";
import { translator } from "@/lib/i18n/translator";

import { CaregiverApplicationForm } from "./caregiver-application-form";
import * as formState from "./form-state";
import * as labels from "./labels";
import type { StepNumber } from "./labels";
import { CAREGIVER_DRAFT_STORAGE_KEY, saveCaregiverDraft } from "./storage";

const read = (file: string) => readFileSync(path.join(process.cwd(), file), "utf8");
const API_SKILLS = [
  ...read("../api/app/routers/reference.py").matchAll(/Skill\.([A-Z_]+): "([^"]+)"/g),
].map(([, code, label_it]) => ({ code: code.toLowerCase(), kind: "activity", label_it }));

const sent: Array<Record<string, unknown>> = [];

function fullState(): formState.CaregiverFormState {
  return {
    ...formState.createInitialFormState(),
    first_name: "Олена",
    last_name: "Коваль",
    birth_date: "1980-05-02",
    gender: "female",
    email: "olena@example.org",
    phone: "+39 000 1234567",
    municipality_code: "037006",
    municipality: { istat_code: "037006", name: "Bologna", province: "BO", cap: "40121" },
    languages: [{ id: "l", language: "uk", level: "native" }],
    skills: { dementia: { selected: true, years_experience: "4" } },
    qualifications: [
      {
        id: "q",
        type: "oss",
        title: "",
        issuer: "Регіон",
        issued_on: "2020-06-15",
        expires_on: "2030-06-15",
      },
    ],
    availabilities: [
      {
        ...formState.createEmptyAvailability(),
        type: "night",
        weekdays: [1, 2],
        start_time: "22:00",
        end_time: "06:30",
        min_weeks: "4",
        max_weeks: "9",
      },
    ],
    cooking_styles: ["mediterranea"],
    diets_handled: ["low_salt"],
    bio: "Люблю готувати.",
  };
}

function open(step: StepNumber, state = fullState(), locale = "uk") {
  saveCaregiverDraft({ step, state });
  const view = render(<CaregiverApplicationForm />);
  const picker = screen.getByLabelText("Language / Lingua");
  expect(picker).toHaveValue("it");
  fireEvent.change(picker, { target: { value: locale } });
  return view;
}

/** What is still in Latin letters on a Ukrainian page, without the names that stay so. */
function untranslated(container: HTMLElement): string[] {
  const page = container.cloneNode(true) as HTMLElement;
  page
    .querySelectorAll('select[id]:not([name]), label:has(+ select:not([name])), [lang="it"]')
    .forEach((el) => el.remove());
  const words = [...page.querySelectorAll("*")].flatMap((el) => [
    ...[...el.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent ?? ""),
    ...["aria-label", "placeholder"].map((name) => el.getAttribute(name) ?? ""),
  ]);
  const names =
    /\bBO\b|\bCAP\b|prontoBadante|OpenStreetMap|via (Roma 5|Emilia)|Parma|Bologna|Modena|OSS|UNI 11766|Operatore Socio-Sanitario|Regione Emilia-Romagna|assistente familiare|\S+@example\.org/g;
  return words.map((w) => w.replace(names, "").trim()).filter((w) => /[A-Za-zÀ-ÿ]{2,}/.test(w));
}

beforeEach(() => {
  sent.length = 0;
  vi.stubGlobal("scrollTo", vi.fn());
  vi.stubGlobal("fetch", async (request: Request) => {
    const { pathname } = new URL(request.url);
    if (pathname === "/reference/skills") return Response.json(API_SKILLS);
    sent.push(await request.json());
    return Response.json({ first_name: "Олена" }, { status: 201 });
  });
});

afterEach(() => {
  cleanup();
  sessionStorage.clear();
  vi.unstubAllGlobals();
});

it("has every text in every language, with the same blanks", () => {
  const blanks = (text: string) => (text.match(/\{\w+\}/g) ?? []).sort();
  for (const [italian, translations] of Object.entries(TEXTS)) {
    expect(translations, italian).toHaveLength(LOCALES.length - 1);
    for (const text of translations) {
      expect(text.trim(), italian).not.toBe("");
      expect(blanks(text), italian).toEqual(blanks(italian));
    }
    expect(translations[2], `Ukrainian of ${italian}`).toMatch(/[А-яІіЇїЄєҐґ]|@/);
  }
});

it("translates every option, step, skill and error", () => {
  const options = [
    labels.GENDER_OPTIONS,
    labels.LANGUAGE_LEVEL_OPTIONS,
    labels.QUALIFICATION_TYPE_OPTIONS,
    labels.AVAILABILITY_TYPE_OPTIONS,
    labels.DIET_OPTIONS,
  ].flatMap((list) => list.map(({ label }) => label));
  const days = labels.WEEKDAY_OPTIONS.flatMap(({ short, full }) => [short, full]);
  const steps = labels.APPLICATION_STEPS.flatMap((s) => [s.shortTitle, s.title, s.description]);
  // The messages of the checks, with their numbers.
  const limits = formState as unknown as Record<string, number>;
  const source = read("src/components/caregiver/form-state.ts");
  const errors = [...source.matchAll(/["`]([A-ZÈ][^"`\n]* [^"`\n]*\.)["`]/g)].map(([, text]) =>
    text.replace(/\$\{(\w+)\}/g, (_, name: string) => String(limits[name])),
  );
  expect(API_SKILLS).toHaveLength(13);
  expect(errors.length).toBeGreaterThan(50);
  const fields = [...source.matchAll(/^ +"?[\w.]+"?: "([A-Z][^"/]*)",$/gm)].map(([, name]) => name);
  expect(fields.length).toBeGreaterThan(20);
  const all = [
    ...options,
    ...days,
    ...steps,
    ...labels.SUGGESTED_COOKING_STYLES,
    ...API_SKILLS.map((s) => s.label_it),
    ...errors,
    ...fields,
  ];
  expect(all.filter((text) => !Object.hasOwn(TEXTS, text))).toEqual([]);
});

it.each([1, 2, 3, 4, 5, 6, 7, 8] as const)("leaves nothing in Italian on step %i", async (step) => {
  const { container } = open(step);
  if (step === 4 || step === 8) await screen.findAllByText(/Деменція/);
  expect(untranslated(container)).toEqual([]);
  expect(container.querySelector('[lang="uk"]')).not.toBeNull();
  const { violations } = await axe.run(container, {
    rules: { "color-contrast": { enabled: false }, region: { enabled: false } },
  });
  expect(violations.map((v) => v.id)).toEqual([]);
});

it.each([1, 2, 3, 5, 6, 7] as const)(
  "shows the errors of step %i in the language chosen, also after a change",
  (step) => {
    const empty = formState.createInitialFormState();
    empty.max_distance_km = "x";
    empty.qualifications = [formState.createEmptyQualification()];
    const { container } = open(step, empty);
    fireEvent.click(screen.getByRole("button", { name: "Далі" }));
    const summary = screen.getByRole("alert");
    expect(within(summary).getAllByRole("listitem").length).toBeGreaterThan(0);
    expect(untranslated(container)).toEqual([]);
    const picker = screen.getByLabelText("Language / Lingua");
    fireEvent.change(picker, { target: { value: "it" } });
    expect(summary).toHaveTextContent("Controlla i campi evidenziati per continuare.");
  },
);

it("sends and saves the same answers, never the language", async () => {
  for (const locale of ["it", "uk"]) {
    const state = { ...fullState(), password: "sicura-password", privacy_accepted: true };
    open(1, state, locale);
    const { t } = translator(locale as "it" | "uk");
    // The password is never restored: everything else comes from the saved answers.
    fireEvent.change(document.getElementById("password")!, { target: { value: state.password } });
    for (let step = 1; step < 8; step += 1)
      fireEvent.click(screen.getByRole("button", { name: t("Avanti") }));
    const saved = sessionStorage.getItem(CAREGIVER_DRAFT_STORAGE_KEY)!;
    expect(Object.keys(JSON.parse(saved)).sort()).toEqual(["state", "step"]);
    expect(Object.keys(JSON.parse(saved).state).sort()).toEqual(Object.keys(state).sort());
    fireEvent.click(screen.getByRole("button", { name: t("Invia candidatura") }));
    await waitFor(() => expect(screen.getByText(t("Candidatura ricevuta"))).toBeInTheDocument());
    if (locale === "uk") expect(untranslated(document.body)).toEqual([]);
    expect(JSON.stringify({ ...localStorage, ...sessionStorage })).not.toMatch(/locale|"uk"/);
    cleanup();
  }
  expect(sent).toHaveLength(2);
  expect(sent[1]).toEqual(sent[0]);
  expect(sent[0]).toMatchObject({ cooking_styles: ["mediterranea"], diets_handled: ["low_salt"] });
});

it("never guesses the language from the browser", () => {
  vi.stubGlobal("navigator", { ...navigator, language: "uk-UA", languages: ["uk-UA"] });
  render(<CaregiverApplicationForm />);
  expect(screen.getByLabelText("Language / Lingua")).toHaveValue("it");
  expect(screen.getByRole("button", { name: "Avanti" })).toBeInTheDocument();
});

it("says that the Italian privacy text counts, and shows it", () => {
  open(7, fullState(), "ro");
  expect(screen.getByText(/contează textul italian/)).toBeInTheDocument();
  const original = screen.getByText("Leggi il testo italiano").closest("details")!;
  expect(original).toHaveAttribute("lang", "it");
  expect(original).toHaveTextContent("cancelliamo i dati dopo 6 mesi");
});

it("answers an unknown error with a general message", () => {
  expect(translator("en").message("Livello CCNL: Campo obbligatorio.")).toMatch(/please check/i);
  expect(translator("it").message("Campo obbligatorio.")).toBe("Campo obbligatorio.");
  expect(translator("es").label("siciliana")).toBe("siciliana");
});

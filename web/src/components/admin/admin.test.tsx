// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";

import { Dashboard } from "./dashboard";
import { LlmCalls } from "./llm-calls";
import { WeightsEditor } from "./weights-editor";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const created_at = "2026-12-16T12:00:00Z";
const weights = {
  skills_fit: 0.25,
  experience: 0.15,
  language: 0.15,
  habits: 0.1,
  religious_respect: 0.05,
  intimate_care_preference: 0.05,
  proximity: 0.15,
  qualifications: 0.1,
};

it("shows seeded counts, zero statuses, percentages, latency and small USD costs", async () => {
  vi.stubGlobal("fetch", async () =>
    Response.json({
      caregivers_by_status: { active: 149, candidate: 29, busy: 22 },
      requests_by_status: { submitted: 30 },
      matches_last_30d: 17,
      acceptance_rate: 0.625,
      llm_cost_usd_last_30d: "0.001002",
      avg_match_latency_s: 2.5,
    }),
  );
  render(<Dashboard />);
  expect(await screen.findByRole("heading", { name: "Badanti 200" })).toBeVisible();
  expect(screen.getByRole("heading", { name: "Richieste 30" })).toBeVisible();
  expect(screen.getByText("Attive").nextElementSibling).toHaveTextContent("149");
  expect(screen.getByText("Ricevuta").nextElementSibling).toHaveTextContent("30");
  expect(screen.getByText("Chiusa").nextElementSibling).toHaveTextContent("0");
  for (const text of ["17", "62,5%", "0,001002 USD", "2,5 s"])
    expect(screen.getByText(text)).toBeVisible();
});

it("validates the live total, preserves a rejected draft, saves a version and shows history", async () => {
  const user = userEvent.setup();
  const puts: unknown[] = [];
  vi.stubGlobal("fetch", async (req: Request) => {
    if (new URL(req.url).pathname === "/admin/audit")
      return Response.json({
        total: 3,
        items: [
          {
            id: 3,
            action: "admin.weights_created",
            entity_type: "scoring_weights",
            entity_id: "3",
            at: created_at,
          },
          {
            id: 2,
            action: "admin.weights_created",
            entity_type: "scoring_weights",
            entity_id: "2",
            at: created_at,
          },
          {
            id: 1,
            action: "auth.login",
            entity_type: "user",
            entity_id: "private",
            at: created_at,
          },
        ],
      });
    if (req.method === "GET") return Response.json({ version: 2, weights, created_at });
    const body = await req.json();
    puts.push(body);
    if (puts.length === 1) return Response.json({ detail: "private@example.org" }, { status: 422 });
    return Response.json({ ...body, version: 3, created_at });
  });
  render(<WeightsEditor />);
  const skills = await screen.findByRole("slider", { name: "Competenze" });
  expect(screen.getAllByRole("slider")).toHaveLength(8);
  expect(skills).toHaveAccessibleDescription(/bisogni/);
  const save = screen.getByRole("button", { name: "Salva nuova versione" });
  expect(save).toBeDisabled();
  fireEvent.change(skills, { target: { value: "0.35" } });
  expect(screen.getByText(/Totale 110%/)).toBeVisible();
  expect(save).toBeDisabled();
  fireEvent.change(screen.getByRole("slider", { name: "Esperienza" }), {
    target: { value: "0.05" },
  });
  expect(screen.getByText("Totale 100%")).toBeVisible();
  await user.click(save);
  expect(await screen.findByRole("alert")).toHaveTextContent(/Pesi non validi.*100%/);
  expect(document.body).not.toHaveTextContent("private");
  expect(skills).toHaveAttribute("aria-valuetext", "35%");
  await user.click(save);
  expect(await screen.findByText("Versione 3 salvata.")).toBeVisible();
  expect(puts).toEqual(
    Array(2).fill({ weights: { ...weights, skills_fit: 0.35, experience: 0.05 } }),
  );
  expect(save).toBeDisabled();
  await user.click(screen.getByRole("button", { name: "Cronologia versioni" }));
  expect(await screen.findByText(/Versione 2 ·/)).toBeVisible();
  expect(screen.getByText(/Versione 1 · Iniziale/)).toBeVisible();
  expect(screen.getAllByRole("listitem")).toHaveLength(3);
  expect(document.body).not.toHaveTextContent("private");
});

it("distinguishes missing call metrics from zero and pages through calls", async () => {
  const user = userEvent.setup();
  vi.stubGlobal("fetch", async (req: Request) => {
    const page = new URL(req.url).searchParams.get("page");
    return Response.json({
      total: 21,
      items: [
        {
          id: page,
          created_at,
          purpose: "judge",
          model: "demo",
          prompt_version: "judge@1",
          input_tokens: 0,
          output_tokens: null,
          cost_usd: page === "1" ? "0.000001" : null,
          latency_ms: 0,
          success: page === "1",
        },
      ],
    });
  });
  render(<LlmCalls />);
  const table = within(await screen.findByRole("table", { name: "Chiamate all'AI" }));
  for (const cell of [
    "Valutazione",
    "demo",
    "judge@1",
    "0 / —",
    "0,000001 USD",
    "0 ms",
    "Riuscita",
  ])
    expect(table.getByText(cell)).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Successiva" }));
  expect(await screen.findByText("Errore")).toBeVisible();
  expect(screen.getByText("—")).toBeVisible();
  expect(screen.getByRole("button", { name: "Successiva" })).toBeDisabled();
  await user.click(screen.getByRole("button", { name: "Precedente" }));
  expect(await screen.findByText("Riuscita")).toBeVisible();
});

it("allows retry after a load error and handles an empty log", async () => {
  const user = userEvent.setup();
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockResolvedValueOnce(Response.json({ detail: "private" }, { status: 500 }))
      .mockResolvedValueOnce(Response.json({ total: 0, items: [] })),
  );
  render(<LlmCalls />);
  await user.click(await screen.findByRole("button", { name: "Riprova" }));
  expect(await screen.findByText("Nessuna chiamata registrata.")).toBeVisible();
});

it("tries the new weights on the searches already done, without saving", async () => {
  const user = userEvent.setup();
  const calls: string[] = [];
  const caregiver = { percent_before: 80, percent_after: 71.5 };
  const search = { completed_at: created_at, only_first_three: false, changed: false };
  vi.stubGlobal("fetch", async (req: Request) => {
    if (req.method === "GET") return Response.json({ version: 2, weights, created_at });
    calls.push(`${req.method} ${new URL(req.url).pathname}`);
    return Response.json({
      searches: [
        {
          ...search,
          match_id: "m-1",
          request_id: "abcdef01-0000",
          changed: true,
          caregivers: [
            { ...caregiver, name: "Sara Nuova", rank_before: null, rank_after: 1 },
            { ...caregiver, name: "Anna Prima", rank_before: 1, rank_after: 2 },
            { ...caregiver, name: "Eva Fuori", rank_before: 3, rank_after: null },
          ],
        },
        {
          ...search,
          match_id: "m-2",
          request_id: "abcdef02-0000",
          only_first_three: true,
          caregivers: [{ ...caregiver, name: "Mai Vista", rank_before: 1, rank_after: 1 }],
        },
      ],
    });
  });
  render(<WeightsEditor />);
  const skills = await screen.findByRole("slider", { name: "Competenze" });
  const attempt = screen.getByRole("button", { name: "Prova sulle ricerche fatte" });
  expect(attempt).toBeDisabled();
  fireEvent.change(skills, { target: { value: "0.35" } });
  fireEvent.change(screen.getByRole("slider", { name: "Esperienza" }), {
    target: { value: "0.05" },
  });
  await user.click(attempt);
  const region = await screen.findByRole("region", { name: "Che cosa cambierebbe" });
  expect(region).toHaveTextContent("cambierebbero in 1 ricerche (2 in tutto)");
  expect(region).toHaveTextContent("In 1 ricerche più vecchie");
  expect(region).toHaveTextContent(/Sara NuovaEntra al 1º postoda 80% a 72%/);
  expect(region).toHaveTextContent(/Anna PrimaDal 1º al 2º posto/);
  expect(region).toHaveTextContent(/Eva FuoriEsce dalle prime tre/);
  expect(region).not.toHaveTextContent("Mai Vista");
  expect(calls).toEqual(["POST /admin/weights/preview"]);
  // It belongs to those weights only.
  fireEvent.change(skills, { target: { value: "0.3" } });
  expect(screen.queryByRole("region")).not.toBeInTheDocument();
});

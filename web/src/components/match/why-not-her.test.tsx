// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, expect, it, vi } from "vitest";

import { WhyNotHer, whyNotText } from "./why-not-her";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const answer = {
  caregiver_id: "c-1",
  caregiver_name: "Elena Popa",
  reason: "requirements" as const,
  place: null,
  judged: null,
  percent: null,
  checks: [
    {
      filter: "status_active" as const,
      passed: false,
      requested_it: "disponibile",
      offered_it: "sospesa da un operatore",
    },
    {
      filter: "pets" as const,
      passed: true,
      requested_it: "animali in casa",
      offered_it: "accetta animali",
    },
  ],
};

it("reads nothing until asked, then explains one caregiver", async () => {
  const paths: string[] = [];
  vi.stubGlobal("fetch", async (input: Request) => {
    const url = new URL(input.url);
    paths.push(url.pathname + url.search);
    return Response.json(
      url.pathname === "/caregivers"
        ? {
            total: 1,
            items: [
              {
                id: "c-1",
                first_name: "Elena",
                last_name: "Popa",
                municipality_name: "Imola",
                status: "suspended",
              },
            ],
          }
        : answer,
    );
  });
  const user = userEvent.setup();
  const { container } = render(<WhyNotHer requestId="r-1" />);
  await user.click(screen.getByText("Perché non un'altra badante?"));
  const search = await screen.findByRole("searchbox");
  expect(paths).toEqual([]);

  await user.type(search, "333 1234567");
  await user.click(screen.getByRole("button", { name: "Cerca" }));
  expect(screen.getByRole("alert")).toHaveTextContent("solo un nome");
  expect(paths).toEqual([]);

  await user.clear(search);
  await user.type(search, "popa");
  await user.click(screen.getByRole("button", { name: "Cerca" }));
  await user.click(await screen.findByRole("button", { name: /Elena Popa.*Imola/ }));
  const list = await screen.findByRole("list", { name: "Requisiti" });
  const [bad, good] = within(list).getAllByRole("listitem");
  expect(bad).toHaveTextContent("Disponibilità: non bastaRichiesto: disponibileLei: sospesa");
  expect(good).toHaveTextContent("Animali: va bene");
  expect(paths).toEqual(["/caregivers?q=popa&size=10", "/requests/r-1/why-not/c-1"]);

  const { violations } = await axe.run(container, {
    rules: { "color-contrast": { enabled: false }, region: { enabled: false } },
  });
  expect(violations.map((v) => v.id)).toEqual([]);
});

it.each([
  [{ reason: "proposed", place: 2, percent: 81.25 }, "2º posto, con il 81%"],
  [{ reason: "ranked_lower", place: 7, judged: 12, percent: 60 }, "7º posto su 12, con il 60%"],
  [{ reason: "not_judged", judged: 12 }, "al massimo 12"],
  [{ reason: "declined" }, "già rifiutata"],
  [{ reason: "replaced" }, "sostituirla"],
  [{ reason: "not_then" }, "nuova ricerca"],
  [{ reason: "not_searched" }, "non c'è ancora"],
] as const)("%o", (changes, words) => {
  expect(whyNotText({ ...answer, ...changes })).toContain(words);
});

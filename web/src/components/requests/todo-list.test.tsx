// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, expect, it, vi } from "vitest";

import { TodoList } from "./todo-list";

const REQUEST = "11111111-1111-1111-1111-111111111111";
const CAREGIVER = "22222222-2222-2222-2222-222222222222";
const EMPTY = {
  compatible_caregivers: [],
  follow_ups: [],
  unanswered_proposals: [],
  expiring_qualifications: [],
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows nothing when there is nothing to do", async () => {
  const fetcher = vi.fn(async () => Response.json(EMPTY));
  vi.stubGlobal("fetch", fetcher);
  render(<TodoList />);
  await waitFor(() => expect(fetcher).toHaveBeenCalled());
  expect(screen.queryByRole("heading")).toBeNull();
});

it("links each thing to do to its page, after a retry", async () => {
  const user = userEvent.setup();
  const answers = [
    Response.json({ detail: "x" }, { status: 503 }),
    Response.json({
      compatible_caregivers: [
        { request_id: REQUEST, requester_name: "Ugo Riva", caregiver_names: ["Eva Rosi"] },
        {
          request_id: CAREGIVER,
          requester_name: "Lia Moro",
          caregiver_names: ["Uno A", "Due B", "Tre C", "Quattro D"],
        },
      ],
      follow_ups: [
        {
          request_id: REQUEST,
          requester_name: "Rita Fabbri",
          caregiver_name: "Ana Pop",
          accepted_on: "2026-11-20",
        },
      ],
      unanswered_proposals: [
        { request_id: REQUEST, requester_name: "Gloria Volta", last_contact_on: "2026-12-18" },
      ],
      expiring_qualifications: [
        {
          caregiver_id: CAREGIVER,
          caregiver_name: "Mara Neri",
          type: "oss",
          expires_on: "2020-01-02",
        },
        {
          caregiver_id: CAREGIVER,
          caregiver_name: "Mara Neri",
          type: "first_aid",
          expires_on: "2999-01-02",
        },
      ],
    }),
  ];
  vi.stubGlobal("fetch", async () => answers.shift());
  const { container } = render(<TodoList />);
  await user.click(await screen.findByRole("button", { name: "Riprova" }));

  expect(await screen.findByRole("heading", { name: "Da fare oggi (6)" })).toBeVisible();
  const list = screen.getByRole("list", { name: "Da fare oggi" });
  const links = within(list).getAllByRole("link");
  expect(links.map((link) => [link.textContent, link.getAttribute("href")])).toEqual([
    ["Rifai la ricerca per Ugo Riva", `/operatore/richieste/${REQUEST}`],
    ["Rifai la ricerca per Lia Moro", `/operatore/richieste/${CAREGIVER}`],
    ["Chiedi a Rita Fabbri come va", `/operatore/richieste/${REQUEST}`],
    ["Richiama Gloria Volta", `/operatore/richieste/${REQUEST}`],
    ["Chiedi a Mara Neri il rinnovo", `/operatore/badanti/${CAREGIVER}`],
    ["Chiedi a Mara Neri il rinnovo", `/operatore/badanti/${CAREGIVER}`],
  ]);
  expect(list).toHaveTextContent("Nuova badante compatibile: Eva Rosi.");
  expect(list).toHaveTextContent("Nuove badanti compatibili (4): Uno A, Due B, Tre C…");
  expect(list).toHaveTextContent("Con Ana Pop dal 20 novembre 2026");
  expect(list).toHaveTextContent("scaduta il 2 gennaio 2020");
  expect(list).toHaveTextContent("scade il 2 gennaio 2999");
  const { violations } = await axe.run(container, {
    rules: { "color-contrast": { enabled: false }, region: { enabled: false } },
  });
  expect(violations.map((v) => v.id)).toEqual([]);
});

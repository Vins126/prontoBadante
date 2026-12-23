// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { PersonalDataCard } from "./personal-data";

const ID = "11111111-1111-1111-1111-111111111111";
const OTHER = "22222222-2222-2222-2222-222222222222";
const replace = vi.fn();
const staff = vi.hoisted(() => ({ role: "admin" }));

vi.mock("next/navigation", () => ({ useRouter: () => ({ replace }) }));
vi.mock("./staff-shell", () => ({ useStaffUser: () => staff }));

const COPY = {
  generated_at: "2026-12-22T10:00:00Z",
  data: { requesters: [{ first_name: "Gloria" }] },
  summary: "DATI DELLA FAMIGLIA\nNome: Gloria\n",
  texts_to_read: ["Richiesta: Testo libero"],
  files: [{ label: "Corso OSS, 03/01/2025", path: "/caregivers/c/qualifications/q/document" }],
  other_request_ids: [OTHER],
};

beforeEach(() => {
  staff.role = "admin";
  replace.mockClear();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

it("is not there for an operator", () => {
  staff.role = "operator";
  const { container } = render(<PersonalDataCard kind="request" id={ID} />);
  expect(container).toBeEmptyDOMElement();
});

it("prepares the copy, says what to read first and saves both files", async () => {
  const user = userEvent.setup();
  const answers = [Response.json({ detail: "x" }, { status: 503 }), Response.json(COPY)];
  const asked: string[] = [];
  vi.stubGlobal("fetch", async (request: Request) => {
    asked.push(new URL(request.url).pathname);
    return answers.shift();
  });
  const blobs: Blob[] = [];
  const names: string[] = [];
  URL.createObjectURL = vi.fn((blob: Blob) => (blobs.push(blob), "blob:x"));
  URL.revokeObjectURL = vi.fn();
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
    this: HTMLAnchorElement,
  ) {
    names.push(this.download);
  });

  const { container } = render(<PersonalDataCard kind="request" id={ID} />);
  await user.click(screen.getByRole("button", { name: "Prepara una copia dei dati" }));
  expect(await screen.findByRole("alert")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Prepara una copia dei dati" }));
  expect(await screen.findByText("Richiesta: Testo libero")).toBeInTheDocument();
  expect(screen.queryByRole("alert")).toBeNull();
  expect(asked[1]).toBe(`/admin/requests/${ID}/personal-data`);
  expect(screen.getByRole("link", { name: "Altra richiesta 1" })).toHaveAttribute(
    "href",
    `/operatore/richieste/${OTHER}`,
  );
  expect(screen.getByRole("link", { name: /Corso OSS/ })).toHaveAttribute(
    "href",
    expect.stringMatching(/\/caregivers\/c\/qualifications\/q\/document$/),
  );
  expect((await axe.run(container)).violations).toEqual([]);

  await user.click(screen.getByRole("button", { name: "Scarica il testo" }));
  await user.click(screen.getByRole("button", { name: "Scarica il JSON" }));
  expect(names).toEqual(["dati-famiglia-2026-12-22.txt", "dati-famiglia-2026-12-22.json"]);
  expect(blobs[0].size).toBe(COPY.summary.length);
  expect(blobs[1].type).toBe("application/json");
});

it("erases only after the word, and says why when it cannot", async () => {
  const user = userEvent.setup();
  const answers = [
    Response.json({ detail: "caregiver is in an open proposal" }, { status: 409 }),
    new Response(null, { status: 204 }),
  ];
  const fetcher = vi.fn<(request: Request) => Promise<Response | undefined>>();
  fetcher.mockImplementation(async () => answers.shift());
  vi.stubGlobal("fetch", fetcher);
  render(<PersonalDataCard kind="caregiver" id={ID} />);
  await user.click(screen.getByRole("button", { name: "Cancella i dati" }));
  const confirm = screen.getByRole("button", { name: "Cancella per sempre" });
  expect(confirm).toBeDisabled();
  await user.type(screen.getByLabelText("Scrivi CANCELLA per confermare"), "cancella");
  await user.click(confirm);
  expect(await screen.findByRole("alert")).toHaveTextContent(/proposta aperta/);
  expect(replace).not.toHaveBeenCalled();
  await user.click(confirm);
  await waitFor(() => expect(replace).toHaveBeenCalledWith("/operatore/badanti"));
  const request = fetcher.mock.calls[1][0];
  expect([request.method, new URL(request.url).pathname]).toEqual([
    "DELETE",
    `/admin/caregivers/${ID}`,
  ]);
});

it("says what to do first when the data cannot be erased", () => {
  render(<PersonalDataCard kind="request" id={ID} blocked="Prima chiudi la richiesta." />);
  expect(screen.getByText("Prima chiudi la richiesta.")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Cancella i dati" })).toBeNull();
});

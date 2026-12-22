// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";

import { CallbackList } from "./callback-list";

const ROSA = {
  id: "11111111-1111-1111-1111-111111111111",
  first_name: "Rosa",
  phone: "+390001234567",
  created_at: new Date(Date.now() - 3 * 3_600_000).toISOString(),
};
const PIERO = { ...ROSA, id: "22222222-2222-2222-2222-222222222222", first_name: "Piero" };

/** Answers the list, then each DELETE with the next status. */
function stub(items: unknown[], statuses: number[] = []) {
  const deleted: string[] = [];
  vi.stubGlobal("fetch", async (request: Request) => {
    if (request.method === "GET") return Response.json(items);
    deleted.push(new URL(request.url).pathname);
    const status = statuses.shift() ?? 204;
    return status === 204 ? new Response(null, { status }) : Response.json({}, { status });
  });
  return deleted;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows nothing when nobody waits", async () => {
  const fetcher = vi.fn(async () => Response.json([]));
  vi.stubGlobal("fetch", fetcher);
  render(<CallbackList />);
  await waitFor(() => expect(fetcher).toHaveBeenCalled());
  expect(screen.queryByRole("heading")).toBeNull();
});

it("deletes only after a confirmation, and keeps the row when it fails", async () => {
  const user = userEvent.setup();
  const deleted = stub([ROSA, PIERO], [503, 204]);
  render(<CallbackList />);
  expect(await screen.findByRole("heading", { name: "Da richiamare (2)" })).toBeVisible();
  expect(screen.getAllByRole("link", { name: "+390001234567" })[0]).toHaveAttribute(
    "href",
    "tel:+390001234567",
  );
  expect(screen.getAllByText("3 ore fa")).toHaveLength(2);

  await user.click(screen.getByRole("button", { name: "Ho chiamato Rosa" }));
  await user.click(screen.getByRole("button", { name: "No, tieni" }));
  expect(deleted).toEqual([]);

  await user.click(screen.getByRole("button", { name: "Ho chiamato Rosa" }));
  await user.click(screen.getByRole("button", { name: "Sì, ho chiamato" }));
  expect(await screen.findByRole("alert")).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Sì, ho chiamato" }));
  expect(await screen.findByRole("heading", { name: "Da richiamare (1)" })).toBeVisible();
  expect(screen.getByRole("status")).toHaveTextContent("Nome e telefono di Rosa cancellati.");
  expect(deleted).toEqual([`/callbacks/${ROSA.id}`, `/callbacks/${ROSA.id}`]);
  expect(screen.queryByText("Rosa")).toBeNull();
});

it("drops a row a colleague already closed", async () => {
  const user = userEvent.setup();
  stub([ROSA], [404]);
  render(<CallbackList />);
  await user.click(await screen.findByRole("button", { name: "Ho chiamato Rosa" }));
  await user.click(screen.getByRole("button", { name: "Sì, ho chiamato" }));
  await waitFor(() => expect(screen.queryByText("Da richiamare (1)")).toBeNull());
});

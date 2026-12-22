// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, expect, it, vi } from "vitest";

import { RememberedDevices } from "./remembered-devices";

const device = (id: string, label: string, current = false) => ({
  id,
  label,
  current,
  created_at: "2026-12-01T10:00:00Z",
  last_used_at: "2026-12-20T10:00:00Z",
  expires_at: "2026-12-31T10:00:00Z",
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function stubApi(devices: unknown[], ...answers: Response[]) {
  const deleted: string[] = [];
  vi.stubGlobal("fetch", async (request: Request) => {
    if (request.method === "GET") return Response.json(devices);
    deleted.push(new URL(request.url).pathname);
    return answers.shift() ?? new Response(null, { status: 204 });
  });
  return deleted;
}

it("shows the computers and forgets one, then the rest", async () => {
  const user = userEvent.setup();
  const deleted = stubApi(
    [
      device("1", "Safari su Mac", true),
      device("2", "Chrome su Windows"),
      device("3", "Firefox su Linux"),
    ],
    Response.json({ detail: "x" }, { status: 503 }),
  );
  const { container } = render(<RememberedDevices />);
  const [mine] = within(await screen.findByRole("list")).getAllByRole("listitem");
  expect(mine).toHaveTextContent(/Safari su Mac.*Questo computer.*ultimo accesso il 20 dicembre/);
  expect((await axe.run(container)).violations).toEqual([]);

  const forget = screen.getByRole("button", { name: /Dimentica Chrome su Windows/ });
  await user.click(forget);
  expect(await screen.findByRole("alert")).toBeInTheDocument();
  await user.click(forget);
  expect(await screen.findByText(/servirà di nuovo il codice/)).toBeInTheDocument();
  expect(screen.queryByText("Chrome su Windows")).toBeNull();
  await user.click(screen.getByRole("button", { name: "Dimentica tutti" }));
  expect(await screen.findByText(/Nessun computer ricordato/)).toBeInTheDocument();
  expect(deleted).toEqual(["/auth/devices/2", "/auth/devices/2", "/auth/devices"]);
});

it("says when there is none", async () => {
  stubApi([]);
  render(<RememberedDevices />);
  expect(await screen.findByText(/Nessun computer ricordato/)).toBeInTheDocument();
});

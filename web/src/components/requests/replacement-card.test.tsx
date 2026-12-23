// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, expect, it, vi } from "vitest";

import type { CareRequestOut } from "./labels";
import { ReplacementCard } from "./replacement-card";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

afterEach(() => {
  cleanup();
  push.mockReset();
  vi.unstubAllGlobals();
});

const request = (overrides: Partial<CareRequestOut>) =>
  ({
    id: "r-1",
    status: "placed",
    can_be_replaced: true,
    replaces_request_id: null,
    replacement_type: null,
    replacements: [],
    ...overrides,
  }) as CareRequestOut;

function stub(answer: () => Response) {
  const bodies: unknown[] = [];
  vi.stubGlobal("fetch", async (input: Request) => {
    expect(new URL(input.url).pathname).toBe("/requests/r-1/replacement");
    bodies.push(await input.json());
    return answer();
  });
  return bodies;
}

it("asks for the dates and opens the new request", async () => {
  const bodies = stub(() => Response.json({ id: "r-2" }, { status: 201 }));
  const user = userEvent.setup();
  const { container } = render(<ReplacementCard request={request({})} />);
  const { violations } = await axe.run(container, {
    rules: { "color-contrast": { enabled: false }, region: { enabled: false } },
  });
  expect(violations.map((v) => v.id)).toEqual([]);

  expect(screen.getByLabelText("Al")).toBeRequired();
  await user.type(screen.getByLabelText("Dal"), "2027-02-01");
  await user.type(screen.getByLabelText("Al"), "2027-02-14");
  await user.click(screen.getByRole("button", { name: "Trova una sostituta" }));
  await waitFor(() => expect(push).toHaveBeenCalledWith("/operatore/richieste/r-2"));
  expect(bodies).toEqual([
    { type: "temporary", period: { start: "2027-02-01", end: "2027-02-14" } },
  ]);
});

it("after the end only a permanent one, without asking which", async () => {
  const bodies = stub(() =>
    Response.json({ detail: "a replacement is already being looked for" }, { status: 409 }),
  );
  const user = userEvent.setup();
  render(<ReplacementCard request={request({ status: "closed" })} />);
  expect(screen.queryByRole("radio")).not.toBeInTheDocument();
  await user.type(screen.getByLabelText("Dal"), "2027-02-01");
  await user.click(screen.getByRole("button", { name: "Trova una sostituta" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("già una sostituzione in corso");
  expect(bodies).toEqual([{ type: "permanent", period: { start: "2027-02-01", end: null } }]);
  expect(push).not.toHaveBeenCalled();
});

it("links the two requests, and offers no second search", () => {
  const item = { id: "r-2", type: "temporary", start: "2027-02-01", end: "2027-02-14" } as const;
  render(
    <ReplacementCard request={request({ replacements: [{ ...item, status: "in_review" }] })} />,
  );
  expect(screen.getByRole("listitem")).toHaveTextContent("per un periodo, dal 1 febbraio 2027");
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
  cleanup();

  const second = { status: "submitted", can_be_replaced: false } as const;
  render(
    <ReplacementCard
      request={request({ ...second, replacement_type: "permanent", replaces_request_id: "r-0" })}
    />,
  );
  expect(screen.getByRole("link", { name: "Apri la prima richiesta" })).toHaveAttribute(
    "href",
    "/operatore/richieste/r-0",
  );
});

it("says nothing about a request without a placement", () => {
  const { container } = render(<ReplacementCard request={request({ can_be_replaced: false })} />);
  expect(container).toBeEmptyDOMElement();
});

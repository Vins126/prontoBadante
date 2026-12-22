// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, expect, it, vi } from "vitest";

import { EmailNotices } from "./email-notices";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function stubApi(...answers: Response[]) {
  const sent: unknown[] = [];
  vi.stubGlobal("fetch", async (request: Request) => {
    if (request.method === "GET") return Response.json({ enabled: true });
    const body: unknown = await request.json();
    sent.push(body);
    return answers.shift() ?? Response.json(body);
  });
  return sent;
}

it("turns the emails off and on again", async () => {
  const user = userEvent.setup();
  const sent = stubApi();
  const { container } = render(<EmailNotices />);
  const box = await screen.findByRole("checkbox", { name: "Mandami gli avvisi" });
  expect(box).toBeChecked();
  await user.click(box);
  expect(box).not.toBeChecked();
  await user.click(box);
  expect(box).toBeChecked();
  expect(sent).toEqual([{ enabled: false }, { enabled: true }]);
  expect((await axe.run(container)).violations).toEqual([]);
});

it("stays as it was when the change is not saved", async () => {
  const user = userEvent.setup();
  stubApi(Response.json({}, { status: 500 }));
  render(<EmailNotices />);
  const box = await screen.findByRole("checkbox");
  await user.click(box);
  expect(await screen.findByRole("alert")).not.toBeEmptyDOMElement();
  expect(box).toBeChecked();
});

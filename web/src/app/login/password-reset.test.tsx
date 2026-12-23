// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, expect, it, vi } from "vitest";

import { NewPasswordForm } from "./nuova-password/new-password-form";
import { RequestResetForm } from "./password/request-reset-form";

function stubApi(...answers: Response[]) {
  const bodies: unknown[] = [];
  vi.stubGlobal("fetch", async (request: Request) => {
    bodies.push(await request.json());
    return answers.shift();
  });
  return bodies;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

it("asks for a link and never says whether the account exists", async () => {
  const user = userEvent.setup();
  const bodies = stubApi(
    Response.json({ detail: "Too many password reset requests" }, { status: 429 }),
    Response.json(null, { status: 202 }),
  );
  const { container } = render(<RequestResetForm />);
  const send = screen.getByRole("button", { name: "Mandami il link" });
  await user.type(screen.getByLabelText("Email"), "ana");
  await user.click(send);
  expect(screen.getByText("Inserisci un indirizzo email valido.")).toBeInTheDocument();
  expect(bodies).toEqual([]);

  await user.type(screen.getByLabelText("Email"), "@example.org ");
  await user.click(send);
  expect(await screen.findByRole("alert")).toHaveTextContent(/riprova tra un'ora/);
  await user.click(send);
  expect(await screen.findByRole("status")).toHaveTextContent(/Se ana@example.org ha un account/);
  expect(bodies[1]).toEqual({ email: "ana@example.org" });
  expect((await axe.run(container)).violations).toEqual([]);
});

it("saves the new password with the token of the link", async () => {
  const user = userEvent.setup();
  window.location.hash = "#abc.1.def";
  const bodies = stubApi(new Response(null, { status: 204 }));
  const { container } = render(<NewPasswordForm />);
  const save = screen.getByRole("button", { name: "Salva la password" });
  await user.type(screen.getByLabelText("Nuova password"), "troppo-cor");
  await user.click(save);
  expect(screen.getByLabelText("Nuova password")).toHaveAccessibleDescription(/deve contenere/);
  expect(bodies).toEqual([]);
  expect((await axe.run(container)).violations).toEqual([]);

  await user.type(screen.getByLabelText("Nuova password"), "ta-adesso");
  await user.click(save);
  expect(await screen.findByRole("status")).toHaveTextContent(/nuova password/);
  expect(bodies).toEqual([{ token: "abc.1.def", password: "troppo-corta-adesso" }]);
  expect(screen.getByRole("link", { name: "Vai all'accesso" })).toHaveAttribute("href", "/login");
});

it("offers a new link when this one is used or expired", async () => {
  const user = userEvent.setup();
  stubApi(Response.json({ detail: "reset link is invalid or expired" }, { status: 400 }));
  render(<NewPasswordForm />);
  await user.type(screen.getByLabelText("Nuova password"), "una-password-lunga");
  await user.click(screen.getByRole("button", { name: "Salva la password" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(/scaduto o è già stato usato/);
  expect(screen.getByRole("link", { name: "Chiedi un nuovo link" })).toHaveAttribute(
    "href",
    "/login/password",
  );
});

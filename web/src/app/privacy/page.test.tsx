// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";

import PrivacyPage from "./page";

afterEach(cleanup);

it("says that the site is a demo, without a data controller or a notice still to come", () => {
  render(<PrivacyPage />);
  const note = screen.getByRole("note");
  expect(note).toHaveTextContent("Questa è una versione dimostrativa.");
  expect(note).toHaveTextContent("non c'è un titolare del trattamento");
  expect(note).toHaveTextContent("Non inserire dati di persone vere, nemmeno i tuoi.");
  expect(screen.getByRole("main")).not.toHaveTextContent(/sarà qui|in arrivo|da definire/i);
});

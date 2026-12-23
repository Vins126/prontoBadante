// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import axe from "axe-core";
import { afterEach, expect, it } from "vitest";

import { MonthlyCost } from "./monthly-cost";

afterEach(cleanup);

const COST = {
  low: 1640,
  high: 2310,
  weekly_hours: null,
  too_much_for_one: false,
  lines: [
    {
      label_it: "Livello CS",
      pay: 1193.84,
      thirteenth: 116.14,
      severance: 111.84,
      contributions: 226.98,
      total: 1648.8,
    },
  ],
  leaves_out_it: ["scatti di anzianità"],
  valid_from: "2026-01-01",
  valid_to: "2026-12-31",
  expired: false,
  source: "https://example.org/tabella.pdf",
  source_it: "Minimi 2026",
};

it("gives a range, what it leaves out and where it comes from", () => {
  render(<MonthlyCost cost={COST} />);
  expect(screen.getByText("da 1.640 a 2.310 euro al mese")).toBeInTheDocument();
  expect(screen.getByText("scatti di anzianità")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Minimi 2026" })).toHaveAttribute("href", COST.source);
  expect(screen.queryByRole("table")).not.toBeInTheDocument();
  expect(screen.queryByText(/valgono fino/)).not.toBeInTheDocument();
});

it("shows the figures to the operator and never hides an expired table", async () => {
  const { container } = render(
    <MonthlyCost cost={{ ...COST, expired: true, too_much_for_one: true }} showLines />,
  );
  const row = screen.getByRole("row", { name: /Livello CS/ });
  expect(within(row).getAllByRole("cell").at(-1)).toHaveTextContent("1.648,80");
  expect(screen.getByText(/valgono fino al 31 dicembre 2026/)).toBeInTheDocument();
  expect(screen.getByText(/seconda persona/)).toBeInTheDocument();
  const { violations } = await axe.run(container, {
    rules: { "color-contrast": { enabled: false }, region: { enabled: false } },
  });
  expect(violations.map((v) => v.id)).toEqual([]);
});

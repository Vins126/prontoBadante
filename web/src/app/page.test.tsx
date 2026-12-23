// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import Home from "./page";

afterEach(() => {
  cleanup();
  vi.unstubAllEnvs();
});

describe("Home", () => {
  it("links every path", () => {
    render(<Home />);
    for (const [name, href] of [
      ["Cerco una badante", "/richiesta"],
      ["Sono una badante", "/candidatura"],
      ["Controlla la tua richiesta", "/richiesta/stato"],
      ["Privacy", "/privacy"],
      ["Area badanti", "/login?next=/badante"],
      ["Accesso operatori", "/login"],
    ]) {
      expect(screen.getByRole("link", { name })).toHaveAttribute("href", href);
    }
  });

  it.each([undefined, "", "  "])("shows no phone when it is not configured (%j)", (value) => {
    vi.stubEnv("NEXT_PUBLIC_CONTACT_PHONE", value);
    const { container } = render(<Home />);
    expect(container.querySelector("a[href^='tel:']")).toBeNull();
    expect(container).not.toHaveTextContent("Telefono");
  });

  it("shows the configured phone as a link to call", () => {
    vi.stubEnv("NEXT_PUBLIC_CONTACT_PHONE", "+39 000 1234567");
    render(<Home />);
    expect(screen.getByRole("link", { name: "Telefono: +39 000 1234567" })).toHaveAttribute(
      "href",
      "tel:+390001234567",
    );
  });

  it("offers the simulated call only where it runs, and never next to a real number", () => {
    const link = () => screen.queryByRole("link", { name: /Fatti chiamare/ });
    render(<Home />);
    expect(link()).toBeNull();
    cleanup();
    vi.stubEnv("NEXT_PUBLIC_PHONE_DEMO_URL", "ws://localhost:8090");
    render(<Home />);
    expect(link()).toHaveAttribute("href", "/telefonata");
    expect(link()).toHaveAttribute("target", "_blank");
    cleanup();
    vi.stubEnv("NEXT_PUBLIC_CONTACT_PHONE", "+39 000 1234567");
    render(<Home />);
    expect(link()).toBeNull();
  });
});

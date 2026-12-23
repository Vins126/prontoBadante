// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { startCall, type CallEnd } from "./phone-call";
import { SimulatedCall } from "./simulated-call";

vi.mock("./phone-call", () => ({ startCall: vi.fn() }));

const press = vi.fn();
const hangUp = vi.fn();
let line: { onAnswer: () => void; onEnd: (end: CallEnd) => void };

beforeEach(() => {
  vi.mocked(startCall).mockImplementation((_url, events) => {
    line = events;
    return { press, hangUp };
  });
});
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

function click(name: string) {
  fireEvent.click(screen.getByRole("button", { name }));
}

describe("SimulatedCall", () => {
  it("opens no microphone before the answer", () => {
    render(<SimulatedCall url="ws://localhost:8090" />);
    expect(screen.getByRole("status")).toHaveTextContent("ti sta chiamando");
    expect(startCall).not.toHaveBeenCalled();
    click("Rispondi");
    expect(startCall).toHaveBeenCalledWith("ws://localhost:8090", expect.anything());
    expect(screen.queryByRole("group", { name: "Tastiera" })).toBeNull();
  });

  it("sends the keys, hash included", () => {
    render(<SimulatedCall url="ws://x" />);
    click("Rispondi");
    act(() => line.onAnswer());
    for (const key of ["0", "5", "cancelletto"]) click(key);
    expect(press.mock.calls.flat()).toEqual(["0", "5", "#"]);
  });

  it.each<[CallEnd, string]>([
    ["end", "Telefonata finita"],
    ["person", "Qui risponderebbe un operatore"],
    ["dropped", "È caduta la linea"],
    ["no-microphone", "Non sento il microfono"],
    ["unreachable", "L'assistente non risponde"],
  ])("says how it ended (%s) and can call again", (end, title) => {
    render(<SimulatedCall url="ws://x" />);
    click("Rispondi");
    act(() => line.onEnd(end));
    expect(screen.getByRole("heading", { name: title })).toBeVisible();
    click("Richiama");
    expect(startCall).toHaveBeenCalledTimes(2);
  });

  it("hangs up with the button and when the page closes", () => {
    const { unmount } = render(<SimulatedCall url="ws://x" />);
    click("Rispondi");
    act(() => line.onAnswer());
    click("Riaggancia");
    expect(hangUp).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("heading", { name: "Hai riagganciato" })).toBeVisible();
    unmount();
    expect(hangUp).toHaveBeenCalledTimes(2);
  });
});

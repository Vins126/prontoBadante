// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { useState } from "react";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { formatPlace, parseAddress, type Place } from "./address";
import { AddressPicker } from "./address-picker";

const HOUSE = {
  street: "Via Farini",
  house_number: "3",
  postal_code: "41121",
  municipality: { istat_code: "036023", name: "Modena", province: "MO", cap: "41121" },
  lat: 44.6465,
  lon: 10.9262,
};

function Harness({ onPlace }: { onPlace?: (place: Place) => void }) {
  const [place, setPlace] = useState<Place>({ municipality: null, address: null });
  return (
    <>
      <label htmlFor="box">Indirizzo</label>
      <p id="hint">Scrivi la via</p>
      <AddressPicker
        inputId="box"
        hintId="hint"
        value={place}
        onChange={(next) => {
          setPlace(next);
          onPlace?.(next);
        }}
        positionHint="Solo se sei a casa."
        municipalityField={<input id="box" placeholder="Comune" />}
      />
    </>
  );
}

function stubFetch(body: unknown, status = 200) {
  const requests: Request[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      requests.push(request);
      return new Response(JSON.stringify(body), {
        status,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
  return requests;
}

function stubPosition(answer: "granted" | "denied") {
  Object.defineProperty(navigator, "geolocation", {
    configurable: true,
    value: {
      getCurrentPosition: (ok: PositionCallback, fail: PositionErrorCallback) =>
        answer === "granted"
          ? ok({ coords: { latitude: 44.6466, longitude: 10.9263 } } as GeolocationPosition)
          : fail({ code: 1 } as GeolocationPositionError),
    },
  });
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  Reflect.deleteProperty(navigator, "geolocation");
});

describe("AddressPicker", () => {
  it("sends the typed address in the body, never in the URL", async () => {
    const requests = stubFetch([HOUSE]);
    render(<Harness />);
    await userEvent.type(screen.getByLabelText("Indirizzo"), "via farini 3");
    await userEvent.click(await screen.findByRole("option"));
    expect(screen.getByText("Via Farini 3, 41121 Modena (MO)")).toBeInTheDocument();
    expect(requests[0].method).toBe("POST");
    expect(requests.every((request) => !request.url.includes("farini"))).toBe(true);
  });

  it("falls back to the municipality when the map server is off", async () => {
    stubFetch({ detail: "address search unavailable" }, 503);
    render(<Harness />);
    await userEvent.type(screen.getByLabelText("Indirizzo"), "via farini");
    expect(await screen.findByPlaceholderText("Comune")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(/non è disponibile/);
    await userEvent.click(screen.getByRole("button", { name: "Cerca invece la via" }));
    expect(screen.getByRole("combobox")).toHaveValue("");
  });

  it("proposes the addresses near the browser's position, to be confirmed", async () => {
    stubPosition("granted");
    const requests = stubFetch([HOUSE]);
    const onPlace = vi.fn();
    render(<Harness onPlace={onPlace} />);
    await userEvent.click(screen.getByRole("button", { name: "Usa la mia posizione" }));
    const option = await screen.findByRole("option", { name: /Via Farini 3/ });
    expect(await requests[0].json()).toEqual({ lat: 44.6466, lon: 10.9263 });
    expect(onPlace).not.toHaveBeenCalled();
    await userEvent.click(option);
    // The street's point is kept, not the exact position of the phone.
    expect(onPlace.mock.lastCall![0].address).toMatchObject({ lat: 44.6465, lon: 10.9262 });
  });

  it.each(["denied", "missing"])("explains what to do when the position is %s", async (kind) => {
    if (kind === "denied") stubPosition("denied");
    render(<Harness />);
    await userEvent.click(screen.getByRole("button", { name: "Usa la mia posizione" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent(/Scrivi la via/));
  });
});

describe("address helpers", () => {
  it("formats a town without a street and rejects damaged saved data", () => {
    const { municipality } = HOUSE;
    expect(formatPlace({ municipality, address: null })).toBe("Modena (MO) — CAP 41121");
    expect(parseAddress({ street: "Via Farini", lat: "x", lon: 1 })).toBeNull();
    expect(parseAddress(null)).toBeNull();
  });
});

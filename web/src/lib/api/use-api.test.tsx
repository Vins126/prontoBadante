// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "./errors";
import { useApi, useApiMutation } from "./use-api";

afterEach(() => {
  cleanup();
});

function Probe({
  fetcher,
  enabled = true,
}: {
  fetcher: (signal: AbortSignal) => Promise<{ value: string }>;
  enabled?: boolean;
}) {
  const { data, error, isLoading, refetch } = useApi(fetcher, [], { enabled });
  return (
    <div>
      <p data-testid="loading">{String(isLoading)}</p>
      <p data-testid="data">{data?.value ?? "none"}</p>
      <p data-testid="error">{error?.message ?? "none"}</p>
      <button type="button" onClick={refetch}>
        Ricarica
      </button>
    </div>
  );
}

function MutationProbe({ mutator }: { mutator: (input: string) => Promise<string> }) {
  const { mutate, data, error, isPending } = useApiMutation(mutator);
  return (
    <div>
      <p data-testid="pending">{String(isPending)}</p>
      <p data-testid="result">{data ?? "none"}</p>
      <p data-testid="mut-error">{error?.message ?? "none"}</p>
      <button
        type="button"
        onClick={() => {
          void mutate("payload").catch(() => {});
        }}
      >
        Esegui
      </button>
    </div>
  );
}

describe("useApi", () => {
  it("loads data and supports refetch", async () => {
    const user = userEvent.setup();
    let count = 0;
    const fetcher = vi.fn(async () => ({ value: `v${++count}` }));

    render(<Probe fetcher={fetcher} />);

    await waitFor(() => {
      expect(screen.getByTestId("data")).toHaveTextContent("v1");
    });
    expect(screen.getByTestId("loading")).toHaveTextContent("false");

    await user.click(screen.getByRole("button", { name: "Ricarica" }));
    await waitFor(() => {
      expect(screen.getByTestId("data")).toHaveTextContent("v2");
    });
    expect(fetcher).toHaveBeenCalledTimes(2);
  });

  it("normalizes rejected errors into ApiError", async () => {
    const fetcher = vi.fn(async () => {
      throw new ApiError("Non autorizzato", { status: 401 });
    });

    render(<Probe fetcher={fetcher} />);

    await waitFor(() => {
      expect(screen.getByTestId("error")).toHaveTextContent("Non autorizzato");
    });
  });

  it("skips fetching when enabled is false and aborts on unmount", () => {
    const disabledFetcher = vi.fn(async () => ({ value: "skipped" }));
    render(<Probe fetcher={disabledFetcher} enabled={false} />);
    expect(disabledFetcher).not.toHaveBeenCalled();
    expect(screen.getByTestId("loading")).toHaveTextContent("false");

    let receivedSignal: AbortSignal | undefined;
    const pendingFetcher = vi.fn(
      (signal: AbortSignal) =>
        new Promise<{ value: string }>(() => {
          receivedSignal = signal;
        }),
    );

    const { unmount } = render(<Probe fetcher={pendingFetcher} enabled />);
    expect(receivedSignal?.aborted).toBe(false);
    unmount();
    expect(receivedSignal?.aborted).toBe(true);
  });
});

describe("useApiMutation", () => {
  it("resolves mutation data and captures ApiError on failure", async () => {
    const user = userEvent.setup();
    const okMutator = vi.fn(async (input: string) => `ok:${input}`);
    render(<MutationProbe mutator={okMutator} />);

    await user.click(screen.getByRole("button", { name: "Esegui" }));
    await waitFor(() => {
      expect(screen.getByTestId("result")).toHaveTextContent("ok:payload");
    });

    cleanup();

    const failMutator = vi.fn(async () => {
      throw new ApiError("Errore server", { status: 500 });
    });
    render(<MutationProbe mutator={failMutator} />);
    await user.click(screen.getByRole("button", { name: "Esegui" }));
    await waitFor(() => {
      expect(screen.getByTestId("mut-error")).toHaveTextContent("Errore server");
    });
  });
});

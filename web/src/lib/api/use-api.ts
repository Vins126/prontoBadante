"use client";

import { useCallback, useEffect, useRef, useState, type DependencyList } from "react";

import { ApiError, toApiError } from "./errors";

export interface UseApiOptions {
  /** When false, the request is not executed until enabled becomes true. Default: true. */
  enabled?: boolean;
}

export interface UseApiResult<T> {
  data: T | undefined;
  error: ApiError | null;
  /** True only while the initial load is pending and no data has arrived yet. */
  isLoading: boolean;
  /** True whenever any request (initial or refetch) is in flight. */
  isValidating: boolean;
  refetch: () => void;
}

type FetchStatus = "idle" | "loading" | "success" | "error";

interface FetchState<T> {
  data: T | undefined;
  error: ApiError | null;
  status: FetchStatus;
}

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException
    ? error.name === "AbortError"
    : error instanceof Error && error.name === "AbortError";
}

/**
 * Lightweight client-side data fetching hook built on top of `openapi-fetch`.
 * Automatically cancels stale requests via `AbortSignal` when dependencies change or on unmount.
 */
export function useApi<T>(
  fetcher: (signal: AbortSignal) => Promise<T>,
  deps: DependencyList,
  options: UseApiOptions = {},
): UseApiResult<T> {
  const { enabled = true } = options;
  const fetcherRef = useRef(fetcher);

  useEffect(() => {
    fetcherRef.current = fetcher;
  });

  const [state, setState] = useState<FetchState<T>>({
    data: undefined,
    error: null,
    status: enabled ? "loading" : "idle",
  });
  const [revision, setRevision] = useState(0);

  const refetch = useCallback(() => {
    setState((prev) => ({ ...prev, status: "loading" }));
    setRevision((n) => n + 1);
  }, []);

  useEffect(() => {
    if (!enabled) return;

    const controller = new AbortController();
    let active = true;
    let settled = false;

    void Promise.resolve().then(() => {
      if (!active || settled || controller.signal.aborted) return;
      setState((prev) => (prev.status === "loading" ? prev : { ...prev, status: "loading" }));
    });

    const run = async () => {
      try {
        const result = await fetcherRef.current(controller.signal);
        settled = true;
        if (!active || controller.signal.aborted) return;
        setState({ data: result, error: null, status: "success" });
      } catch (err: unknown) {
        settled = true;
        if (!active || controller.signal.aborted || isAbortError(err)) return;
        setState((prev) => ({ ...prev, error: toApiError(err), status: "error" }));
      }
    };

    void run();

    return () => {
      active = false;
      controller.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled, revision, ...deps]);

  const isValidating = enabled && state.status === "loading";

  return {
    data: state.data,
    error: state.error,
    isLoading: isValidating && state.data === undefined,
    isValidating,
    refetch,
  };
}

export interface UseApiMutationResult<TInput, TOutput> {
  mutate: (input: TInput) => Promise<TOutput>;
  data: TOutput | undefined;
  error: ApiError | null;
  isPending: boolean;
  reset: () => void;
}

/**
 * Lightweight mutation helper that normalizes errors to `ApiError` and tracks pending state.
 */
export function useApiMutation<TInput, TOutput>(
  mutator: (input: TInput) => Promise<TOutput>,
): UseApiMutationResult<TInput, TOutput> {
  const mutatorRef = useRef(mutator);

  useEffect(() => {
    mutatorRef.current = mutator;
  });

  const [data, setData] = useState<TOutput | undefined>(undefined);
  const [error, setError] = useState<ApiError | null>(null);
  const [isPending, setIsPending] = useState(false);

  const reset = useCallback(() => {
    setData(undefined);
    setError(null);
  }, []);

  const mutate = useCallback(async (input: TInput): Promise<TOutput> => {
    setIsPending(true);
    setError(null);
    try {
      const result = await mutatorRef.current(input);
      setData(result);
      return result;
    } catch (err: unknown) {
      const apiError = toApiError(err);
      setError(apiError);
      throw apiError;
    } finally {
      setIsPending(false);
    }
  }, []);

  return { mutate, data, error, isPending, reset };
}

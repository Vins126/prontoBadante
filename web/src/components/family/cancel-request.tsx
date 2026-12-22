"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { api, toApiError, unwrap, type components } from "@/lib/api/client";

import type { FamilyRequestView } from "./types";

type FamilyReason = components["schemas"]["FamilyCancelIn"]["reason"];

const REASONS: readonly { value: FamilyReason; label: string }[] = [
  { value: "no_longer_needed", label: "Non ne abbiamo più bisogno" },
  { value: "found_elsewhere", label: "Abbiamo già trovato una badante" },
  {
    value: "consent_withdrawn",
    label: "Non voglio più che usiate i dati sulla salute (ritiro il consenso)",
  },
];

/** Cancels the request in two steps, so that a wrong tap cannot do it. */
export function CancelRequest({
  onCancelled,
  onConflict,
}: {
  onCancelled: (request: FamilyRequestView) => void;
  /** The request moved on in the meantime: show where it is now. */
  onConflict: () => void;
}) {
  const [asking, setAsking] = useState(false);
  const [reason, setReason] = useState<FamilyReason>("no_longer_needed");
  const [isSending, setIsSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    if (asking) headingRef.current?.focus();
  }, [asking]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isSending) return;
    setError(null);
    setIsSending(true);
    try {
      onCancelled(unwrap(await api.POST("/family/request/cancel", { body: { reason } })));
    } catch (err: unknown) {
      const apiError = toApiError(err);
      if (apiError.status === 409) {
        onConflict();
        return;
      }
      setError(apiError.message);
      setIsSending(false);
    }
  }

  if (!asking) {
    return (
      <Button
        type="button"
        variant="outline"
        onClick={() => setAsking(true)}
        className="min-h-14 px-6 text-lg font-bold"
      >
        Annulla la richiesta
      </Button>
    );
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="flex w-full flex-col gap-5 rounded-xl border-2 border-border p-5"
    >
      <div className="flex flex-col gap-2">
        <h3 ref={headingRef} tabIndex={-1} className="text-xl font-bold outline-none">
          Vuoi annullare la richiesta?
        </h3>
        <p className="text-lg leading-relaxed">
          Smetteremo di cercare una badante. Se cambi idea, dovrai inviare una nuova richiesta.
        </p>
      </div>
      <fieldset className="flex flex-col gap-3">
        <legend className="mb-3 text-lg font-bold">Perché?</legend>
        {REASONS.map((option) => (
          <label
            key={option.value}
            className="flex min-h-14 cursor-pointer items-center gap-3 rounded-xl border-2 border-border px-4 py-3 text-lg has-checked:border-brand has-checked:bg-accent"
          >
            <input
              type="radio"
              name="cancel-reason"
              value={option.value}
              checked={reason === option.value}
              onChange={() => setReason(option.value)}
              className="size-6 shrink-0 accent-brand"
            />
            {option.label}
          </label>
        ))}
      </fieldset>
      {error && (
        <p role="alert" className="text-lg font-bold text-red-900">
          {error}
        </p>
      )}
      <div className="flex flex-col gap-3 sm:flex-row">
        <Button type="submit" disabled={isSending} className="min-h-14 px-6 text-lg font-bold">
          {isSending ? "Annullamento in corso..." : "Sì, annulla la richiesta"}
        </Button>
        <Button
          type="button"
          variant="outline"
          disabled={isSending}
          onClick={() => setAsking(false)}
          className="min-h-14 px-6 text-lg font-bold"
        >
          No, torna indietro
        </Button>
      </div>
    </form>
  );
}

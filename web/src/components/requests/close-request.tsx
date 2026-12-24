"use client";

import { useId, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { api, unwrap, useApiMutation, type components } from "@/lib/api/client";
import type { RequestStatus } from "@/lib/labels";

import type { CareRequestSummary } from "./labels";

type CloseReason = components["schemas"]["CloseReason"];

export const REASON_LABEL: Record<CloseReason, string> = {
  no_longer_needed: "La famiglia non ne ha più bisogno",
  found_elsewhere: "La famiglia ha trovato un'altra soluzione",
  consent_withdrawn: "La famiglia ritira il consenso sui dati di salute",
  no_suitable_caregiver: "Nessuna badante adatta",
  family_unreachable: "La famiglia non risponde",
  duplicate: "Richiesta doppia",
};

/** What the button does in each status; the others cannot be closed from here. */
const ACTION: Partial<Record<RequestStatus, "Annulla la richiesta" | "Chiudi la richiesta">> = {
  submitted: "Annulla la richiesta",
  in_review: "Annulla la richiesta",
  proposed: "Chiudi la richiesta",
  outcome_sent: "Chiudi la richiesta",
};

export function CloseRequest({
  requestId,
  status,
  onClosed,
  onError,
}: {
  requestId: string;
  status: RequestStatus;
  onClosed: (summary: CareRequestSummary) => void;
  onError: (err: unknown) => void;
}) {
  const reasonId = useId();
  const [reason, setReason] = useState<CloseReason | "">("");
  const [confirming, setConfirming] = useState(false);
  const close = useApiMutation<CloseReason, CareRequestSummary>(async (value) =>
    unwrap(
      await api.POST("/requests/{request_id}/close", {
        params: { path: { request_id: requestId } },
        body: { reason: value },
      }),
    ),
  );

  const action = ACTION[status];
  if (!action) return null;

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!reason) return;
    if (!confirming) {
      setConfirming(true);
      return;
    }
    try {
      onClosed(await close.mutate(reason));
    } catch (err: unknown) {
      setConfirming(false);
      onError(err);
    }
  }

  return (
    <Card className="mt-6">
      <CardHeader>
        <CardTitle>
          <h2 className="text-lg font-semibold">{action}</h2>
        </CardTitle>
        <CardDescription className="text-sm">
          Se la famiglia rinuncia o non si può andare avanti. Una richiesta chiusa non si riapre.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={handleSubmit} className="flex flex-col items-start gap-4">
          <div className="flex w-full max-w-md flex-col gap-1.5">
            <Label htmlFor={reasonId}>Motivo</Label>
            <select
              id={reasonId}
              value={reason}
              required
              disabled={close.isPending}
              onChange={(e) => {
                setReason(e.target.value as CloseReason);
                setConfirming(false);
              }}
              className="h-10 rounded-lg border border-input bg-background px-2.5 text-sm focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none"
            >
              <option value="" disabled>
                Scegli un motivo
              </option>
              {Object.entries(REASON_LABEL).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </div>
          <p role="status" className="text-sm empty:hidden">
            {confirming ? "Sei sicuro? Premi di nuovo per confermare." : ""}
          </p>
          <div className="flex flex-wrap gap-3">
            <Button
              type="submit"
              variant={confirming ? "destructive" : "outline"}
              className="h-10 px-4"
              disabled={!reason || close.isPending}
            >
              {close.isPending ? "Chiusura in corso..." : confirming ? "Conferma" : action}
            </Button>
            {confirming ? (
              <Button
                type="button"
                variant="ghost"
                className="h-10 px-4"
                disabled={close.isPending}
                onClick={() => setConfirming(false)}
              >
                Indietro
              </Button>
            ) : null}
          </div>
        </form>
      </CardContent>
    </Card>
  );
}

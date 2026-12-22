"use client";

import { useEffect, useRef, useState } from "react";

import { skillLabel } from "@/components/caregiver-review/labels";
import { describeTimes } from "@/components/form/schedule-times";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { api, toApiError, unwrap, unwrapVoid, type components } from "@/lib/api/client";

import { AVAILABILITY_TYPE_LABELS, WEEKDAY_OPTIONS } from "./labels";

type Proposal = components["schemas"]["CaregiverAskOut"];

type ViewState =
  | { kind: "loading" }
  | { kind: "ready"; proposal: Proposal }
  | { kind: "answered"; available: boolean }
  | { kind: "gone"; message: string }
  | { kind: "error"; message: string };

const EXPIRED = "Questo link non è valido o è scaduto. Se vuoi rispondere, contatta l'operatore.";
const CLOSED =
  "Questa proposta non è più aperta: hai già risposto, oppure ti abbiamo mandato un link più recente. Per qualsiasi dubbio contatta l'operatore.";

const DATE_FORMAT = new Intl.DateTimeFormat("it-IT", { dateStyle: "long" });

/** "2027-01-15" is a calendar day: read it as local time, not as UTC midnight. */
function formatDate(value: string): string {
  return DATE_FORMAT.format(new Date(`${value}T00:00:00`));
}

function describeDays(weekdays: number[]): string {
  if (weekdays.length === 7) return "Tutti i giorni";
  return WEEKDAY_OPTIONS.filter((day) => weekdays.includes(day.value))
    .map((day) => day.full)
    .join(", ");
}

function failure(err: unknown): ViewState {
  const apiError = toApiError(err);
  if (apiError.status === 401) return { kind: "gone", message: EXPIRED };
  if (apiError.status === 409) return { kind: "gone", message: CLOSED };
  return { kind: "error", message: apiError.message };
}

/** The token stays in the fragment, which browsers never send: a reload still works. */
function tokenFromUrl(): string {
  return window.location.hash.slice(1);
}

async function fetchProposal(): Promise<ViewState> {
  const token = tokenFromUrl();
  if (!token) return { kind: "gone", message: EXPIRED };
  try {
    return {
      kind: "ready",
      proposal: unwrap(await api.POST("/proposal/view", { body: { token } })),
    };
  } catch (err: unknown) {
    return failure(err);
  }
}

export function ProposalAnswer() {
  const [view, setView] = useState<ViewState>({ kind: "loading" });
  const [isSending, setIsSending] = useState(false);
  const resultRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    let active = true;
    const load = () =>
      void fetchProposal().then((next) => {
        if (active) setView(next);
      });
    load();
    // Another link opened in the same tab changes only the fragment.
    window.addEventListener("hashchange", load);
    return () => {
      active = false;
      window.removeEventListener("hashchange", load);
    };
  }, []);

  useEffect(() => {
    if (view.kind === "answered") resultRef.current?.focus();
  }, [view.kind]);

  async function answer(available: boolean) {
    setIsSending(true);
    try {
      unwrapVoid(
        await api.POST("/proposal/answer", { body: { token: tokenFromUrl(), available } }),
      );
      setView({ kind: "answered", available });
    } catch (err: unknown) {
      setView(failure(err));
    } finally {
      setIsSending(false);
    }
  }

  if (view.kind === "loading") {
    return (
      <p role="status" className="text-lg">
        Stiamo aprendo la proposta...
      </p>
    );
  }

  if (view.kind === "gone" || view.kind === "error") {
    return (
      <Card className="border-2 border-border">
        <CardContent className="flex flex-col gap-5 p-6">
          <p role="alert" className="text-lg font-bold">
            {view.message}
          </p>
          {view.kind === "error" ? (
            <Button
              type="button"
              className="min-h-14 self-start px-6 text-lg font-bold"
              onClick={() => {
                setView({ kind: "loading" });
                void fetchProposal().then(setView);
              }}
            >
              Riprova
            </Button>
          ) : null}
        </CardContent>
      </Card>
    );
  }

  if (view.kind === "answered") {
    return (
      <Card className="border-2 border-border">
        <CardContent className="flex flex-col gap-3 p-6">
          <h2 ref={resultRef} tabIndex={-1} className="text-2xl font-bold outline-none">
            {view.available ? "Grazie, abbiamo registrato il tuo sì" : "Grazie per la risposta"}
          </h2>
          <p className="text-lg">
            {view.available
              ? "Ora proponiamo il tuo nome alla famiglia. Ti contattiamo noi appena risponde."
              : "Non succede nulla: resti nel nostro elenco e ti contatteremo per altre richieste."}
          </p>
        </CardContent>
      </Card>
    );
  }

  const { proposal } = view;
  const start = proposal.start_time?.slice(0, 5) ?? "";
  const end = proposal.end_time?.slice(0, 5) ?? "";
  const rows: [string, string][] = [
    ["Tipo di lavoro", AVAILABILITY_TYPE_LABELS[proposal.care_type]],
    ["Giorni", describeDays(proposal.weekdays)],
  ];
  const times = describeTimes(proposal.care_type, start, end);
  if (times) rows.push(["Orario", times]);
  rows.push([
    "Periodo",
    proposal.end_date
      ? `Dal ${formatDate(proposal.start_date)} al ${formatDate(proposal.end_date)}`
      : `Dal ${formatDate(proposal.start_date)}, senza una data di fine`,
  ]);
  rows.push([
    "Dove",
    proposal.distance_km === null
      ? proposal.municipality_name
      : `${proposal.municipality_name}, a circa ${Math.max(1, proposal.distance_km)} km da te`,
  ]);
  if (proposal.skills.length > 0) {
    rows.push(["Cosa serve", proposal.skills.map((skill) => skillLabel[skill]).join(", ")]);
  }
  if (proposal.needs_driver) rows.push(["Patente", "Serve saper guidare"]);
  if (proposal.private_room_available !== null) {
    rows.push([
      "Stanza",
      proposal.private_room_available ? "Una stanza solo per te" : "Non c'è una stanza solo per te",
    ]);
  }

  return (
    <div className="flex flex-col gap-5">
      <Card className="border-2 border-border">
        <CardContent className="p-5 sm:p-6">
          <dl className="flex flex-col gap-3 text-lg">
            {rows.map(([label, value]) => (
              <div key={label} className="flex flex-col sm:flex-row sm:gap-4">
                <dt className="text-base text-muted-foreground sm:w-36 sm:shrink-0 sm:pt-0.5">
                  {label}
                </dt>
                <dd className="font-medium">{value}</dd>
              </div>
            ))}
          </dl>
        </CardContent>
      </Card>
      <section aria-labelledby="proposal-question" className="flex flex-col gap-3">
        <h2 id="proposal-question" className="text-2xl font-bold">
          Sei disponibile?
        </h2>
        <p className="text-base">
          Se dici di sì, proponiamo il tuo nome alla famiglia. Non è ancora un impegno di lavoro.
          Puoi rispondere una volta sola.
        </p>
        <div className="flex flex-col gap-3 sm:flex-row">
          <Button
            type="button"
            disabled={isSending}
            onClick={() => void answer(true)}
            className="min-h-14 flex-1 text-lg font-bold"
          >
            Sì, sono disponibile
          </Button>
          <Button
            type="button"
            variant="outline"
            disabled={isSending}
            onClick={() => void answer(false)}
            className="min-h-14 flex-1 border-2 text-lg font-bold"
          >
            No, non posso
          </Button>
        </div>
      </section>
    </div>
  );
}

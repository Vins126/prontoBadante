"use client";

import { useState, type FormEvent } from "react";
import { Check, Search, X } from "lucide-react";

import { StatusBadge } from "@/components/caregiver-review/status-badge";
import { municipalityLabel } from "@/components/requests/labels";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api, unwrap, useApi, type components } from "@/lib/api/client";

import { differenceLabel } from "./alternatives";
import { formatPercent } from "./labels";

type WhyNotOut = components["schemas"]["WhyNotOut"];

const MAX_FOUND = 10;

export function whyNotText(result: WhyNotOut): string {
  const { place, judged, percent } = result;
  const rate = percent === null ? "" : `, con il ${formatPercent(String(percent))}%`;
  switch (result.reason) {
    case "proposed":
      return `È tra le badanti proposte: ${place}º posto${rate}.`;
    case "declined":
      return "La famiglia l'ha già rifiutata: non viene proposta di nuovo.";
    case "replaced":
      return "Ha già lavorato per questa famiglia: questa richiesta serve a sostituirla.";
    case "requirements":
      return "Oggi non rispetta tutti i requisiti della richiesta.";
    case "ranked_lower":
      return `Rispetta i requisiti, ma altre sono più adatte: ${place}º posto su ${judged}${rate}.`;
    case "not_judged":
      return `Rispetta i requisiti, ma l'AI ne confronta al massimo ${judged}: altre avevano più esperienza nei bisogni richiesti o erano più vicine.`;
    case "not_then":
      return "Oggi rispetta i requisiti, ma nell'ultima ricerca non c'era. Avvia una nuova ricerca per confrontarla.";
    case "not_searched":
      return "Rispetta i requisiti. Per questa richiesta non c'è ancora una ricerca conclusa.";
  }
}

/** Closed until asked: it reads the needs of the person, and every answer is in the access log. */
export function WhyNotHer({ requestId }: { requestId: string }) {
  const [open, setOpen] = useState(false);
  return (
    <details
      className="rounded-xl border bg-card"
      onToggle={(event) => setOpen(event.currentTarget.open)}
    >
      <summary className="cursor-pointer px-5 py-4 text-lg font-semibold">
        Perché non un&apos;altra badante?
      </summary>
      {open && <SearchCaregiver requestId={requestId} />}
    </details>
  );
}

function SearchCaregiver({ requestId }: { requestId: string }) {
  const [text, setText] = useState("");
  const [q, setQuery] = useState("");
  const [invalid, setInvalid] = useState(false);
  const [chosen, setChosen] = useState<string | null>(null);
  const { data, error } = useApi(
    async (signal) =>
      unwrap(
        await api.GET("/caregivers", {
          params: { query: { q, size: MAX_FOUND } },
          signal,
          cache: "no-store",
        }),
      ),
    [q],
    { enabled: q !== "" },
  );

  function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    // Sent in a GET query: never phone numbers, emails or control characters.
    if (/[^\p{L}\p{M} '’\-]/u.test(text)) {
      setInvalid(true);
      return;
    }
    setChosen(null);
    setQuery(text.trim());
  }

  return (
    <div className="space-y-4 px-5 pb-5">
      <form
        role="search"
        onSubmit={handleSearch}
        className="flex max-w-lg flex-wrap items-end gap-2"
      >
        <label className="min-w-0 flex-1 text-base font-medium">
          Nome o cognome della badante
          <Input
            type="search"
            className="mt-1 h-11"
            autoComplete="off"
            maxLength={80}
            value={text}
            aria-invalid={invalid}
            onChange={(event) => {
              setText(event.target.value);
              setInvalid(false);
            }}
          />
        </label>
        <Button type="submit" className="h-11 px-4 text-base" disabled={!text.trim()}>
          <Search aria-hidden="true" /> Cerca
        </Button>
        {invalid && (
          <p role="alert" className="w-full text-destructive">
            Scrivi solo un nome o un cognome.
          </p>
        )}
      </form>
      {error && (
        <p role="alert" className="text-destructive">
          {error.message}
        </p>
      )}
      {q && data && (
        <>
          <p role="status">
            {data.total === 0
              ? "Nessuna badante con questo nome."
              : data.total > data.items.length
                ? `Trovate ${data.total}: ecco le prime ${data.items.length}. Scrivi anche il cognome.`
                : "Scegli la badante."}
          </p>
          <ul aria-label="Badanti trovate" className="space-y-2">
            {data.items.map((item) => (
              <li key={item.id}>
                <Button
                  type="button"
                  variant="outline"
                  aria-pressed={chosen === item.id}
                  className="h-auto min-h-11 max-w-full flex-wrap justify-start gap-x-3 gap-y-1 px-4 py-2 text-left text-base whitespace-normal"
                  onClick={() => setChosen(item.id)}
                >
                  <span className="font-semibold">
                    {item.first_name} {item.last_name}
                  </span>
                  <span>{municipalityLabel(item.municipality_name)}</span>
                  <StatusBadge status={item.status} />
                </Button>
              </li>
            ))}
          </ul>
        </>
      )}
      {chosen && <Answer key={chosen} requestId={requestId} caregiverId={chosen} />}
    </div>
  );
}

function Answer({ requestId, caregiverId }: { requestId: string; caregiverId: string }) {
  const { data, error, refetch } = useApi(
    async (signal) =>
      unwrap(
        await api.GET("/requests/{request_id}/why-not/{caregiver_id}", {
          params: { path: { request_id: requestId, caregiver_id: caregiverId } },
          signal,
          cache: "no-store",
        }),
      ),
    [requestId, caregiverId],
  );
  if (error) {
    return (
      <div role="alert" className="flex flex-wrap items-center gap-3">
        {error.message}
        <Button variant="outline" onClick={refetch}>
          Riprova
        </Button>
      </div>
    );
  }
  if (!data) return <p role="status">Un momento…</p>;
  // Once she is proposed or placed here, her hours can look taken by this same request.
  const checks = data.reason === "proposed" ? [] : data.checks;
  return (
    <Card>
      <CardContent className="space-y-4">
        <h3 className="text-lg font-bold wrap-anywhere">{data.caregiver_name}</h3>
        <p role="status">{whyNotText(data)}</p>
        {checks.length > 0 && (
          <ul aria-label="Requisiti" className="grid gap-2 md:grid-cols-2">
            {checks.map((check) => (
              <li
                key={check.filter}
                className={
                  check.passed
                    ? "flex gap-2.5 rounded-md border px-3 py-2"
                    : "flex gap-2.5 rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-amber-950"
                }
              >
                {check.passed ? (
                  <Check className="mt-0.5 size-5 shrink-0 text-brand" aria-hidden="true" />
                ) : (
                  <X className="mt-0.5 size-5 shrink-0" aria-hidden="true" />
                )}
                <div className="min-w-0 text-sm wrap-anywhere">
                  <p className="text-base font-medium">
                    {differenceLabel[check.filter]}: {check.passed ? "va bene" : "non basta"}
                  </p>
                  <p>Richiesto: {check.requested_it}</p>
                  <p>Lei: {check.offered_it}</p>
                </div>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

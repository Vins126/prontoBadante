"use client";

import { useRouter } from "next/navigation";
import { useId, useState } from "react";
import { Info, Mail, Pencil, Phone, Search } from "lucide-react";
import { toast } from "sonner";

import { isStringArray, isStringOrNull } from "@/components/staff/drafts";
import { useStaffDraft } from "@/components/staff/use-staff-draft";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { formatDateTimeIt, type CareRequestOut } from "@/components/requests/labels";
import { api, toApiError, unwrap, useApi, useApiMutation } from "@/lib/api/client";
import { cn } from "@/lib/utils";

import {
  contactDraft,
  dependsOnCaregiver,
  differenceLabel,
  whereIt,
  type AlternativeOut,
  type AlternativesOut,
} from "./alternatives";
import { channelLabel, type ContactChannel } from "./labels";
import { RequestTermsForm, type CareRequestTerms } from "./request-terms-form";

const NOTICE = "rounded-lg border bg-muted/40 px-3.5 py-2.5 text-sm";
const ALERT =
  "rounded-lg border border-destructive/30 bg-destructive/10 px-3.5 py-2.5 text-sm text-destructive";

/** A search with no result: who comes closest, how to reach the family, how to try again. */
export function NoMatchPanel({ requestId }: { requestId: string }) {
  const router = useRouter();
  const params = { path: { request_id: requestId } };
  const {
    data: request,
    error: requestError,
    refetch: refetchRequest,
  } = useApi<CareRequestOut>(
    async (signal) => unwrap(await api.GET("/requests/{request_id}", { params, signal })),
    [requestId],
  );
  const {
    data: found,
    error: foundError,
    refetch: refetchFound,
  } = useApi<AlternativesOut>(
    async (signal) =>
      unwrap(await api.GET("/requests/{request_id}/alternatives", { params, signal })),
    [requestId],
  );
  const [selected, setSelected] = useStaffDraft<string[]>(
    `request:${requestId}:alternatives`,
    [],
    isStringArray,
  );
  const [editedMessage, setEditedMessage] = useStaffDraft<string | null>(
    `request:${requestId}:message`,
    null,
    isStringOrNull,
  );
  const contact = useApiMutation<{ channel: ContactChannel; message: string | null }, unknown>(
    async ({ channel, message }) =>
      unwrap(
        await api.POST("/requests/{request_id}/family-contact", {
          params,
          body: { channel, message_it: message },
        }),
      ),
  );
  const search = useApiMutation<CareRequestTerms | null, void>(async (terms) => {
    if (terms) unwrap(await api.PUT("/requests/{request_id}/terms", { params, body: terms }));
    const started = unwrap(await api.POST("/requests/{request_id}/matches", { params }));
    // A new search starts from a clean page: the message was about the old one.
    setSelected(undefined);
    setEditedMessage(undefined);
    router.push(
      `/operatore/richieste/${requestId}/match/${started.match_id}?job=${started.job_id}`,
    );
  });
  const pending = contact.isPending || search.isPending;

  const [editing, setEditing] = useState(false);
  const messageId = useId();

  async function run(action: () => Promise<unknown>, done?: string) {
    try {
      await action();
      if (done) toast.success(done);
    } catch (err: unknown) {
      const apiError = toApiError(err);
      toast.error(
        apiError.status === 409
          ? "Nel frattempo la richiesta è cambiata. Ora vedi lo stato aggiornato."
          : apiError.message,
      );
      if (apiError.status === 409) refetchRequest();
    }
    refetchFound();
  }

  const error = requestError ?? foundError;
  if (error && !(request && found)) {
    return (
      <div className="flex flex-col items-start gap-3">
        <p role="alert" className={ALERT}>
          {error.message}
        </p>
        <Button
          type="button"
          variant="outline"
          onClick={() => {
            refetchRequest();
            refetchFound();
          }}
        >
          Riprova
        </Button>
      </div>
    );
  }
  if (!request || !found) {
    return <p className="text-muted-foreground">Cerco le badanti più vicine alla richiesta…</p>;
  }
  if (request.status !== "in_review" && request.status !== "proposed") {
    return (
      <p className={NOTICE}>
        Questa ricerca non ha trovato badanti, ma la richiesta è andata avanti. Torna alla richiesta
        per vedere a che punto è.
      </p>
    );
  }

  const chosen = found.alternatives.filter((a) => selected.includes(a.caregiver_id));
  const message = editedMessage ?? contactDraft(chosen);
  const { requester } = request;

  return (
    <div className="flex flex-col gap-5">
      <p className={NOTICE}>
        Nessuna badante disponibile rispetta tutti i requisiti di questa richiesta.
        {found.alternatives.length > 0
          ? " Qui sotto trovi le più vicine: scegli quali proporre alla famiglia."
          : " Non ce ne sono nemmeno di abbastanza vicine: senti la famiglia per capire cosa si può cambiare."}
      </p>

      {found.matching_now > 0 ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-sm text-emerald-950">
          <span>
            {found.matching_now === 1
              ? "Ora una badante rispetta tutti i requisiti."
              : `Ora ${found.matching_now} badanti rispettano tutti i requisiti.`}
          </span>
          <Button
            type="button"
            size="sm"
            disabled={pending}
            onClick={() => void run(() => search.mutate(null))}
            className="gap-2"
          >
            <Search className="size-4" aria-hidden="true" />
            Cerca di nuovo
          </Button>
        </div>
      ) : null}

      {found.alternatives.length > 0 ? (
        <section aria-labelledby={`${messageId}-alt`} className="flex flex-col gap-3">
          <h2 id={`${messageId}-alt`} className="text-lg font-semibold">
            Badanti più vicine alla richiesta
          </h2>
          <p className="flex items-start gap-2 text-sm text-muted-foreground">
            <Info className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            Non hanno una percentuale di compatibilità, perché l&apos;AI valuta solo chi rispetta
            tutti i requisiti.
          </p>
          <ul className="grid gap-4 md:grid-cols-3">
            {found.alternatives.map((alternative) => (
              <li key={alternative.caregiver_id}>
                <AlternativeCard
                  alternative={alternative}
                  checked={selected.includes(alternative.caregiver_id)}
                  onToggle={(on) =>
                    setSelected(
                      on
                        ? [...selected, alternative.caregiver_id]
                        : selected.filter((id) => id !== alternative.caregiver_id),
                    )
                  }
                />
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>
            <h2 className="text-lg font-semibold">Contatta la famiglia</h2>
          </CardTitle>
          <p className="text-sm">
            {requester.first_name} {requester.last_name} ·{" "}
            <a className="break-all underline" href={`mailto:${requester.email}`}>
              {requester.email}
            </a>
            {requester.phone ? (
              <>
                {" "}
                ·{" "}
                <a className="underline" href={`tel:${requester.phone.replace(/\s+/g, "")}`}>
                  {requester.phone}
                </a>
              </>
            ) : null}
          </p>
          {requester.prefers_phone_call ? (
            <p className="text-sm font-medium">Preferisce essere chiamata al telefono.</p>
          ) : null}
          {found.last_contact ? (
            <p className="text-sm text-muted-foreground">
              Ultimo contatto: {channelLabel[found.last_contact.channel]},{" "}
              {formatDateTimeIt(found.last_contact.contacted_at)}.
            </p>
          ) : null}
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          <Label htmlFor={messageId}>Messaggio per la famiglia</Label>
          <textarea
            id={messageId}
            value={message}
            onChange={(e) => setEditedMessage(e.target.value)}
            maxLength={4000}
            rows={10}
            aria-describedby={`${messageId}-help`}
            className="w-full rounded-md border bg-background px-3 py-2 text-sm focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none"
          />
          <p id={`${messageId}-help`} className="text-xs text-muted-foreground">
            Saluto iniziale e firma si aggiungono da soli. Non scrivere dati sulla salute.
          </p>
          <div className="flex flex-wrap gap-3">
            <Button
              type="button"
              className="gap-2"
              disabled={pending || !message.trim()}
              onClick={() =>
                void run(
                  () => contact.mutate({ channel: "email", message }),
                  "Email inviata alla famiglia.",
                )
              }
            >
              <Mail className="size-4" aria-hidden="true" />
              Invia per email
            </Button>
            <Button
              type="button"
              variant="outline"
              className="gap-2"
              disabled={pending}
              onClick={() =>
                void run(
                  () => contact.mutate({ channel: "phone", message: null }),
                  "Telefonata registrata.",
                )
              }
            >
              <Phone className="size-4" aria-hidden="true" />
              Ho telefonato alla famiglia
            </Button>
            {editedMessage !== null ? (
              <Button type="button" variant="ghost" onClick={() => setEditedMessage(undefined)}>
                Riscrivi in base alle badanti scelte
              </Button>
            ) : null}
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>
            <h2 className="text-lg font-semibold">La famiglia accetta un cambiamento?</h2>
          </CardTitle>
          <p className="text-sm text-muted-foreground">
            Aggiorna la richiesta con ciò che avete concordato: la ricerca riparte subito.
          </p>
        </CardHeader>
        <CardContent>
          {editing ? (
            <RequestTermsForm
              request={request}
              pending={pending}
              onSubmit={(terms) => void run(() => search.mutate(terms))}
            />
          ) : (
            <Button
              type="button"
              variant="outline"
              className="gap-2"
              onClick={() => setEditing(true)}
            >
              <Pencil className="size-4" aria-hidden="true" />
              Modifica la richiesta
            </Button>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

interface AlternativeCardProps {
  alternative: AlternativeOut;
  checked: boolean;
  onToggle: (on: boolean) => void;
}

function AlternativeCard({ alternative, checked, onToggle }: AlternativeCardProps) {
  const id = useId();
  const count = alternative.differences.length;
  return (
    <Card className={cn("h-full", checked && "ring-2 ring-primary")}>
      <CardHeader className="gap-1">
        <CardTitle>
          <h3 className="text-lg">{alternative.caregiver_display_name}</h3>
        </CardTitle>
        <p className="text-sm text-muted-foreground">
          <span className="inline-block first-letter:uppercase">{whereIt(alternative)}</span> ·{" "}
          {count === 1 ? "1 requisito non rispettato" : `${count} requisiti non rispettati`}
        </p>
      </CardHeader>
      <CardContent className="flex flex-1 flex-col gap-3">
        <ul className="flex flex-col gap-2">
          {alternative.differences.map((d) => (
            <li
              key={d.filter}
              className="rounded-md bg-amber-50 px-2.5 py-2 text-sm text-amber-950"
            >
              <p className="font-medium">{differenceLabel[d.filter]}</p>
              <p>Richiesto: {d.requested_it}</p>
              <p>Lei: {d.offered_it}</p>
            </li>
          ))}
        </ul>
        {dependsOnCaregiver(alternative) ? (
          <p className="text-sm text-muted-foreground">
            Cambiare la richiesta non basta: distanza ed esperienza dipendono dalla badante.
          </p>
        ) : null}
        <div className="mt-auto flex items-center gap-2">
          <input
            id={id}
            type="checkbox"
            className="size-4"
            checked={checked}
            onChange={(e) => onToggle(e.target.checked)}
          />
          <Label htmlFor={id}>Proponi {alternative.caregiver_display_name}</Label>
        </div>
      </CardContent>
    </Card>
  );
}

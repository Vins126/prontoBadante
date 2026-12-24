"use client";

import { useId, useState, type FormEvent } from "react";

import { channelLabel, followUpLabel, outcomeLabel } from "@/components/match/labels";
import { useStaffUser } from "@/components/staff/staff-shell";
import { useStaffDraft } from "@/components/staff/use-staff-draft";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { api, toApiError, unwrap, useApi, type components } from "@/lib/api/client";

import { REASON_LABEL } from "./close-request";
import { formatDateTimeIt } from "./labels";

type DiaryEntry = components["schemas"]["DiaryEntry"];

const MAX_NOTE = 2000;
const isText = (value: unknown): value is string =>
  typeof value === "string" && value.length <= MAX_NOTE;

const look = (labels: Record<string, string>, value: string | null | undefined) =>
  (value && labels[value]) || "";

/** What happened, in words. An event of a newer API shows nothing rather than its code. */
export function diaryText(entry: DiaryEntry): string | null {
  const her = entry.person ?? "la badante";
  const channel = look(channelLabel, entry.value);
  const reason = look(REASON_LABEL, entry.value);
  switch (entry.action) {
    case "request.submitted":
      return "Richiesta arrivata";
    case "request.consent_confirmed":
      return "Consenso confermato";
    case "request.amended":
      return "Richiesta modificata";
    case "request.family_contacted":
      return `Famiglia contattata${channel && ` (${channel})`}`;
    case "request.cancelled":
      return `Richiesta annullata${reason && `: ${reason}`}`;
    case "request.closed":
      return `Richiesta chiusa${reason && `: ${reason}`}`;
    case "request.replacement_started":
      return entry.value === "temporary"
        ? "Cercata una sostituta per un periodo"
        : "Cercata una nuova badante";
    case "request.created_as_replacement":
      return "Nata dalla sostituzione di una badante";
    case "request.assigned":
      return `Richiesta affidata a ${entry.person ?? "un collega"}`;
    case "request.note_added":
      return "Nota";
    case "match.decided":
      return `Scelta ${her}`;
    case "match.choice_undone":
      return `Annullata la scelta: ${her}`;
    case "match.caregiver_asked":
      return `Chiesta la disponibilità: ${her}`;
    case "match.caregiver_answered":
      return `${entry.value === "yes" ? "Ha detto sì" : "Ha detto no"}: ${her}`;
    case "match.sent":
      return `Proposta alla famiglia${channel && ` (${channel})`}: ${her}`;
    case "match.family_accepted":
      return "La famiglia ha detto sì dalla sua pagina";
    case "match.outcome_recorded":
      return look(outcomeLabel, entry.value) || "Risposta della famiglia registrata";
    case "match.follow_up_recorded":
      return `Come va: ${look(followUpLabel, entry.value) || "registrato"}`;
    default:
      return null;
  }
}

const KIND: Record<string, string> = { family: "Famiglia", caregiver: "Badante" };

/** The story of the request, the internal notes and who follows it. */
export function RequestDiary({
  requestId,
  refreshKey,
}: {
  requestId: string;
  /** Read again when it changes, e.g. the status of the request. */
  refreshKey: string;
}) {
  const user = useStaffUser();
  const noteId = useId();
  const operatorId = useId();
  const [note, setNote] = useStaffDraft(`note:${requestId}`, "", isText);
  const [chosen, setChosen] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [failed, setFailed] = useState("");
  const [done, setDone] = useState("");
  const path = { request_id: requestId };
  const { data, error, refetch } = useApi(
    async (signal) =>
      unwrap(
        await api.GET("/requests/{request_id}/diary", {
          params: { path: { request_id: requestId } },
          signal,
          cache: "no-store",
        }),
      ),
    [requestId, refreshKey],
  );

  async function run(action: () => Promise<unknown>, message: string): Promise<boolean> {
    setPending(true);
    setFailed("");
    setDone("");
    try {
      await action();
      setDone(message);
      refetch();
      return true;
    } catch (err: unknown) {
      setFailed(toApiError(err).message);
      return false;
    } finally {
      setPending(false);
    }
  }

  async function handleNote(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = note.trim();
    if (!text) return;
    const saved = await run(
      async () =>
        unwrap(
          await api.POST("/requests/{request_id}/notes", { params: { path }, body: { text } }),
        ),
      "Nota salvata.",
    );
    if (saved) setNote(undefined);
  }

  async function handleAssign(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!chosen) return;
    const saved = await run(
      async () =>
        unwrap(
          await api.PUT("/requests/{request_id}/operator", {
            params: { path },
            body: { operator_id: chosen },
          }),
        ),
      "Richiesta affidata.",
    );
    if (saved) setChosen(null);
  }

  async function handleDelete(id: string) {
    if (deleting !== id) {
      setDeleting(id);
      return;
    }
    await run(
      async () =>
        unwrap(
          await api.DELETE("/requests/{request_id}/notes/{note_id}", {
            params: { path: { ...path, note_id: id } },
          }),
        ),
      "Nota cancellata.",
    );
    setDeleting(null);
  }

  const current = data?.assigned_operator_id ?? "";
  const known = data?.operators.some((operator) => operator.id === current);
  const entries = (data?.entries ?? []).flatMap((entry) => {
    const text = diaryText(entry);
    return text ? [{ entry, text }] : [];
  });

  return (
    <Card className="mt-6">
      <CardHeader>
        <CardTitle>
          <h2 className="text-lg font-semibold">Diario della richiesta</h2>
        </CardTitle>
        <CardDescription className="text-sm">
          Che cosa è successo e le note tra colleghi. La famiglia le può leggere solo se chiede una
          copia dei suoi dati.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-6">
        {failed && (
          <p role="alert" className="text-destructive">
            {failed}
          </p>
        )}
        <p role="status" className="text-sm empty:hidden">
          {done}
        </p>
        {error ? (
          <div role="alert" className="flex flex-wrap items-center gap-3">
            {error.message}
            <Button variant="outline" onClick={refetch}>
              Riprova
            </Button>
          </div>
        ) : !data ? (
          <p>Caricamento…</p>
        ) : (
          <>
            <form onSubmit={handleAssign} className="flex flex-wrap items-end gap-3">
              <div className="flex w-full max-w-xs flex-col gap-1.5">
                <Label htmlFor={operatorId}>Chi segue la richiesta</Label>
                <select
                  id={operatorId}
                  value={chosen ?? current}
                  disabled={pending}
                  onChange={(event) => setChosen(event.target.value)}
                  className="h-10 rounded-lg border border-input bg-background px-2.5 text-sm focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none"
                >
                  {!known && (
                    <option value={current} disabled>
                      {current ? "Un account non più attivo" : "Nessuno"}
                    </option>
                  )}
                  {data.operators.map((operator) => (
                    <option key={operator.id} value={operator.id}>
                      {operator.full_name}
                      {operator.id === user?.id && " (tu)"}
                    </option>
                  ))}
                </select>
              </div>
              <Button
                type="submit"
                variant="outline"
                className="h-10 px-4"
                disabled={pending || !chosen || chosen === current}
              >
                Affida
              </Button>
            </form>

            <form onSubmit={handleNote} className="flex flex-col items-start gap-3">
              <div className="flex w-full flex-col gap-1.5">
                <Label htmlFor={noteId}>Nuova nota</Label>
                <textarea
                  id={noteId}
                  value={note}
                  maxLength={MAX_NOTE}
                  rows={3}
                  className="w-full rounded-md border bg-background px-3 py-2 text-base focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none"
                  disabled={pending}
                  aria-describedby={`${noteId}-hint`}
                  onChange={(event) => setNote(event.target.value)}
                />
                <p id={`${noteId}-hint`} className="text-sm text-muted-foreground">
                  Scrivi solo ciò che serve per l&apos;assistenza, senza diagnosi.
                </p>
              </div>
              <Button type="submit" className="h-10 px-4" disabled={pending || !note.trim()}>
                Salva la nota
              </Button>
            </form>

            {entries.length ? (
              <ol aria-label="Diario, dal più vecchio" className="space-y-4 border-l-2 pl-4">
                {entries.map(({ entry, text }, index) => {
                  const id = entry.note_id;
                  const mayDelete = id && (user?.role === "admin" || user?.id === entry.author_id);
                  const who = entry.actor_name ?? KIND[entry.actor_kind];
                  return (
                    <li key={id ?? index} className="text-sm">
                      <p className="font-medium wrap-anywhere">{text}</p>
                      {entry.text && (
                        <p className="mt-1 rounded-lg bg-muted/50 px-3 py-2 whitespace-pre-wrap wrap-anywhere">
                          {entry.text}
                        </p>
                      )}
                      <p className="mt-0.5 text-muted-foreground">
                        <time dateTime={entry.at}>{formatDateTimeIt(entry.at)}</time>
                        {who && `, ${who}`}
                      </p>
                      {mayDelete && (
                        <Button
                          type="button"
                          variant={deleting === id ? "destructive" : "ghost"}
                          className="mt-1 h-9 px-3"
                          disabled={pending}
                          onClick={() => void handleDelete(id)}
                        >
                          {deleting === id ? "Conferma: cancella la nota" : "Cancella la nota"}
                        </Button>
                      )}
                    </li>
                  );
                })}
              </ol>
            ) : (
              <p className="text-sm text-muted-foreground">Non è ancora successo niente.</p>
            )}
          </>
        )}
      </CardContent>
    </Card>
  );
}

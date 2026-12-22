"use client";

import Link from "next/link";
import { useEffect, useId, useState } from "react";
import { ArrowLeft, Info, Mail, Phone } from "lucide-react";
import { toast } from "sonner";

import { isString } from "@/components/staff/drafts";
import { useStaffDraft } from "@/components/staff/use-staff-draft";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { api, toApiError, unwrap, useApi, useApiMutation } from "@/lib/api/client";
import { CAREGIVER_RESERVED } from "@/lib/api/errors";
import { cn } from "@/lib/utils";

import {
  CRITERIA,
  channelLabel,
  followUpLabel,
  formatDistance,
  formatPercent,
  matchStep,
  outcomeLabel,
  type ContactChannel,
  type FollowUpStatus,
  type JobOut,
  type MatchCandidateOut,
  type MatchOut,
  type MatchOutcome,
} from "./labels";
import { NoMatchPanel } from "./no-match-panel";

const POLL_MS = 2000;

export interface MatchCardProps {
  requestId: string;
  matchId: string;
  /** Job of the run, when the page was opened right after starting it (shows its progress). */
  jobId?: string;
}

export function MatchCard({ requestId, matchId, jobId }: MatchCardProps) {
  const [override, setOverride] = useState<MatchOut | null>(null);
  const [conflictNotice, setConflictNotice] = useState<string | null>(null);
  const [announcement, setAnnouncement] = useState("");

  const {
    data: fetched,
    error,
    isLoading,
    refetch,
  } = useApi<MatchOut>(
    async (signal) =>
      unwrap(
        await api.GET("/matches/{match_id}", {
          params: { path: { match_id: matchId } },
          signal,
        }),
      ),
    [matchId],
  );
  const match = override?.id === matchId ? override : (fetched ?? null);
  const step = match ? matchStep(match) : null;
  const running = step === "running";

  const { data: job, refetch: refetchJob } = useApi<JobOut>(
    async (signal) =>
      unwrap(
        await api.GET("/jobs/{job_id}", {
          params: { path: { job_id: jobId ?? "" } },
          signal,
        }),
      ),
    [jobId],
    { enabled: Boolean(jobId) && running },
  );

  // While the run is queued or running, poll every 2 s (spec E3).
  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => {
      setOverride(null);
      refetch();
      if (jobId) refetchJob();
    }, POLL_MS);
    return () => window.clearInterval(timer);
  }, [running, refetch, refetchJob, jobId]);

  const decision = useApiMutation<{ candidateId: string; note: string }, MatchOut>(
    async ({ candidateId, note }) =>
      unwrap(
        await api.POST("/matches/{match_id}/decision", {
          params: { path: { match_id: matchId } },
          body: { candidate_id: candidateId, note: note.trim() || null },
        }),
      ),
  );
  const askByEmail = useApiMutation<void, MatchOut>(async () =>
    unwrap(
      await api.POST("/matches/{match_id}/caregiver-ask", {
        params: { path: { match_id: matchId } },
      }),
    ),
  );
  const caregiverAnswer = useApiMutation<boolean, MatchOut>(async (available) =>
    unwrap(
      await api.POST("/matches/{match_id}/caregiver-answer", {
        params: { path: { match_id: matchId } },
        body: { available },
      }),
    ),
  );
  const undo = useApiMutation<void, MatchOut>(async () =>
    unwrap(
      await api.DELETE("/matches/{match_id}/decision", {
        params: { path: { match_id: matchId } },
      }),
    ),
  );
  const send = useApiMutation<ContactChannel, MatchOut>(async (channel) =>
    unwrap(
      await api.POST("/matches/{match_id}/send", {
        params: { path: { match_id: matchId } },
        body: { channel },
      }),
    ),
  );
  const answer = useApiMutation<{ outcome: MatchOutcome; note: string }, MatchOut>(async (body) =>
    unwrap(
      await api.POST("/matches/{match_id}/outcome", {
        params: { path: { match_id: matchId } },
        body,
      }),
    ),
  );
  const followUp = useApiMutation<FollowUpStatus, MatchOut>(async (status) =>
    unwrap(
      await api.POST("/matches/{match_id}/follow-up", {
        params: { path: { match_id: matchId } },
        body: { status },
      }),
    ),
  );
  const pending = [decision, askByEmail, caregiverAnswer, undo, send, answer, followUp].some(
    (mutation) => mutation.isPending,
  );

  async function run(action: () => Promise<MatchOut>, done: string) {
    setConflictNotice(null);
    try {
      const updated = await action();
      setOverride(updated);
      setAnnouncement(done);
      toast.success(done);
    } catch (err: unknown) {
      const apiError = toApiError(err);
      if (apiError.status === 409) {
        // A colleague moved the match on, or the caregiver is no longer available.
        setOverride(null);
        setConflictNotice(
          apiError.message === CAREGIVER_RESERVED
            ? CAREGIVER_RESERVED
            : "Non è stato possibile: nel frattempo la proposta o la badante sono cambiate. Ora vedi lo stato aggiornato.",
        );
        refetch();
        return;
      }
      toast.error(apiError.message);
    }
  }

  const backHref = `/operatore/richieste/${requestId}`;

  return (
    <main className="mx-auto flex w-full max-w-6xl flex-col gap-5 px-6 py-8">
      <div>
        <Button variant="ghost" size="sm" asChild className="-ml-2 gap-1.5">
          <Link href={backHref}>
            <ArrowLeft className="size-4" aria-hidden="true" />
            Torna alla richiesta
          </Link>
        </Button>
      </div>

      <h1 className="text-2xl font-semibold tracking-tight">Proposta di badanti</h1>

      <p aria-live="polite" className="sr-only">
        {announcement}
      </p>

      {isLoading && !match ? (
        <p className="text-muted-foreground">Caricamento della proposta…</p>
      ) : null}

      {error && !match ? (
        <p
          role="alert"
          className="rounded-lg border border-destructive/30 bg-destructive/10 px-3.5 py-2.5 text-sm text-destructive"
        >
          {error.message}
        </p>
      ) : null}

      {conflictNotice ? (
        <p
          role="alert"
          className="rounded-lg border border-sky-200 bg-sky-50 px-3.5 py-2.5 text-sm text-sky-950"
        >
          {conflictNotice}
        </p>
      ) : null}

      {match && step === "running" ? <RunningPanel job={job} /> : null}

      {match && step === "failed" ? (
        <p
          role="alert"
          className="rounded-lg border border-destructive/30 bg-destructive/10 px-3.5 py-2.5 text-sm text-destructive"
        >
          {match.error?.startsWith("MissingRecordingError")
            ? "L'intelligenza artificiale è in modalità dimostrativa e conosce solo le richieste di esempio. Per cercare una badante per questa richiesta, chi gestisce il sistema deve attivare la modalità reale (LLM_MODE=live)."
            : "La ricerca non è andata a buon fine. Torna alla richiesta e avviala di nuovo."}
        </p>
      ) : null}

      {match && step !== "running" && step !== "failed" ? <MatchNotices match={match} /> : null}

      {match && step === "empty" ? <NoMatchPanel key={matchId} requestId={requestId} /> : null}

      {match && step !== "running" && step !== "failed" && step !== "empty" ? (
        <ProposalView
          key={match.selected_candidate_id ?? "choosing"}
          match={match}
          step={step!}
          pending={pending}
          onDecide={(candidateId, note) =>
            void run(
              () => decision.mutate({ candidateId, note }),
              "Scelta salvata. Ora chiedi alla badante se è disponibile.",
            )
          }
          onRefresh={() => {
            setOverride(null);
            refetch();
          }}
          onAsk={() =>
            void run(
              () => askByEmail.mutate(),
              "Email inviata alla badante. Aspettiamo la risposta.",
            )
          }
          onCaregiverAnswer={(available) =>
            void run(
              () => caregiverAnswer.mutate(available),
              available
                ? "Risposta registrata. Ora puoi inviare la proposta alla famiglia."
                : "Risposta registrata. Scegli un'altra badante.",
            )
          }
          onUndo={() => void run(() => undo.mutate(), "Scelta annullata.")}
          onSend={(channel) =>
            void run(
              () => send.mutate(channel),
              channel === "email"
                ? "Email inviata alla famiglia."
                : "Contatto telefonico registrato.",
            )
          }
          onAnswer={(outcome, note) =>
            void run(
              () => answer.mutate({ outcome, note }),
              `Risposta registrata: ${outcomeLabel[outcome]}.`,
            )
          }
          onFollowUp={(status) =>
            void run(
              () => followUp.mutate(status),
              `Verifica registrata: ${followUpLabel[status]}.`,
            )
          }
        />
      ) : null}
    </main>
  );
}

function RunningPanel({ job }: { job: JobOut | undefined }) {
  const progress = Math.round(Math.min(Math.max(job?.progress ?? 0, 0), 1) * 100);
  return (
    <Card>
      <CardContent className="flex flex-col gap-3 py-6">
        <p className="font-medium">Ricerca delle badanti in corso…</p>
        <div
          role="progressbar"
          aria-label="Avanzamento della ricerca"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={job ? progress : undefined}
          aria-valuetext={job?.progress_message ?? "In elaborazione"}
          className="h-2.5 w-full overflow-hidden rounded-full bg-muted"
        >
          <div
            className={cn(
              "h-full rounded-full bg-primary transition-all",
              !job && "w-1/3 animate-pulse",
            )}
            style={job ? { width: `${progress}%` } : undefined}
          />
        </div>
        <p className="text-sm text-muted-foreground" aria-live="polite">
          {job?.progress_message ?? "In elaborazione"}
        </p>
      </CardContent>
    </Card>
  );
}

/** Facts computed by code that the operator must know before choosing or calling the family. */
function MatchNotices({ match }: { match: MatchOut }) {
  const shown = new Set(match.candidates.map((c) => c.caregiver_id));
  const leftOut = match.declined_caregivers.filter((c) => !shown.has(c.caregiver_id));
  return (
    <>
      {match.missing_private_room ? (
        <p className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-sm text-amber-950">
          <Info className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          Da verificare: è una convivenza, ma la famiglia non ha una stanza privata. Chiedi alla
          badante se per lei va bene.
        </p>
      ) : null}
      {leftOut.length > 0 ? (
        <p className="rounded-lg border bg-muted/40 px-3.5 py-2.5 text-sm">
          Non riproposte perché la famiglia non le ha accettate:{" "}
          {leftOut.map((c) => c.caregiver_display_name).join(", ")}.
        </p>
      ) : null}
    </>
  );
}

interface ProposalViewProps {
  match: MatchOut;
  step: ReturnType<typeof matchStep>;
  pending: boolean;
  onDecide: (candidateId: string, note: string) => void;
  onRefresh: () => void;
  onAsk: () => void;
  onCaregiverAnswer: (available: boolean) => void;
  onUndo: () => void;
  onSend: (channel: ContactChannel) => void;
  onAnswer: (outcome: MatchOutcome, note: string) => void;
  onFollowUp: (status: FollowUpStatus) => void;
}

function ProposalView({
  match,
  step,
  pending,
  onDecide,
  onRefresh,
  onAsk,
  onCaregiverAnswer,
  onUndo,
  onSend,
  onAnswer,
  onFollowUp,
}: ProposalViewProps) {
  const candidates = [...match.candidates].sort((a, b) => a.rank - b.rank);
  const declinedIds = new Set(match.declined_caregivers.map((c) => c.caregiver_id));
  const unavailableIds = new Set(match.unavailable_caregivers.map((c) => c.caregiver_id));
  const [choice, setChoice] = useState<string | null>(null);
  const [note, setNote] = useStaffDraft(
    `match:${match.id}:note`,
    match.operator_note ?? "",
    isString,
  );
  const noteId = useId();
  const choosing = step === "choose";
  const selected = candidates.find((c) => c.id === match.selected_candidate_id) ?? null;

  return (
    <div className="flex flex-col gap-5">
      <p className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-sm text-amber-950">
        <Info className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
        Proposta generata con AI: verifica prima di inviare.
      </p>

      {match.outcome === "declined" ? (
        <p className="rounded-lg border bg-muted/40 px-3.5 py-2.5 text-sm">
          La famiglia non ha accettato la proposta precedente. Scegli un&apos;altra badante.
        </p>
      ) : null}

      {match.outcome_note && match.outcome !== "no_answer" ? (
        <p className="rounded-lg border bg-muted/40 px-3.5 py-2.5 text-sm wrap-anywhere whitespace-pre-wrap">
          <strong>Nota sull&apos;ultima risposta della famiglia:</strong> {match.outcome_note}
        </p>
      ) : null}

      <fieldset className="contents" disabled={!choosing || pending}>
        <legend className="sr-only">Scegli la badante da proporre</legend>
        <ul className="grid gap-4 md:grid-cols-3">
          {candidates.map((candidate) => (
            <li key={candidate.id}>
              <CandidateCard
                candidate={candidate}
                choosing={choosing}
                declined={declinedIds.has(candidate.caregiver_id)}
                unavailable={unavailableIds.has(candidate.caregiver_id)}
                checked={
                  choosing ? choice === candidate.id : candidate.id === match.selected_candidate_id
                }
                onChoose={() => setChoice(candidate.id)}
              />
            </li>
          ))}
        </ul>
      </fieldset>

      {choosing ? (
        <Card>
          <CardContent className="flex flex-col gap-3 py-5">
            <Label htmlFor={noteId}>Nota per la famiglia (facoltativa)</Label>
            <textarea
              id={noteId}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              maxLength={2000}
              rows={3}
              className="w-full rounded-md border bg-background px-3 py-2 text-sm focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none"
            />
            <p className="text-xs text-muted-foreground">
              Finisce nell&apos;email alla famiglia: non scrivere dati sulla salute.
            </p>
            <div>
              <Button
                type="button"
                disabled={!choice || pending}
                onClick={() => choice && onDecide(choice, note)}
              >
                Conferma la scelta
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {step === "ask" && selected ? (
        <AskCard
          name={selected.caregiver_display_name}
          askedAt={match.caregiver_asked_at}
          pending={pending}
          onRefresh={onRefresh}
          onAsk={onAsk}
          onCaregiverAnswer={onCaregiverAnswer}
          onUndo={onUndo}
        />
      ) : null}

      {step === "send" && selected ? (
        <Card>
          <CardContent className="flex flex-col gap-3 py-5">
            <p>
              <strong>{selected.caregiver_display_name}</strong> è disponibile. Come avvisi la
              famiglia?
            </p>
            <div className="flex flex-wrap gap-3">
              <Button
                type="button"
                disabled={pending}
                onClick={() => onSend("email")}
                className="gap-2"
              >
                <Mail className="size-4" aria-hidden="true" />
                Invia alla famiglia per email
              </Button>
              <Button
                type="button"
                variant="outline"
                disabled={pending}
                onClick={() => onSend("phone")}
                className="gap-2"
              >
                <Phone className="size-4" aria-hidden="true" />
                Ho telefonato alla famiglia
              </Button>
              <Button type="button" variant="ghost" disabled={pending} onClick={onUndo}>
                Cambia scelta
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {step === "answer" && match.sent_channel ? (
        <AnswerCard
          match={match}
          channel={match.sent_channel}
          pending={pending}
          onAnswer={onAnswer}
        />
      ) : null}

      {step === "follow_up" ? (
        <Card>
          <CardContent className="flex flex-col gap-3 py-5">
            <p>
              {match.follow_up_status
                ? `Ultima verifica: ${followUpLabel[match.follow_up_status]}. Quando il rapporto finisce, registralo qui: la badante torna disponibile.`
                : "La famiglia ha accettato. Dopo un mese, com'è andata?"}
            </p>
            <div className="flex flex-wrap gap-3">
              {(["going_well", "issues", "ended"] as const).map((status) => (
                <Button
                  key={status}
                  type="button"
                  variant="outline"
                  disabled={pending}
                  onClick={() => onFollowUp(status)}
                >
                  {followUpLabel[status]}
                </Button>
              ))}
            </div>
          </CardContent>
        </Card>
      ) : null}

      {step === "done" ? (
        <p className="rounded-lg border bg-muted/40 px-3.5 py-2.5 text-sm">
          {match.follow_up_status
            ? `Verifica registrata: ${followUpLabel[match.follow_up_status]}.`
            : "Proposta conclusa."}
        </p>
      ) : null}
    </div>
  );
}

const ASKED_AT = new Intl.DateTimeFormat("it-IT", {
  dateStyle: "long",
  timeStyle: "short",
  timeZone: "Europe/Rome",
});

/** The caregiver says yes before the family hears her name. */
function AskCard({
  name,
  askedAt,
  pending,
  onRefresh,
  onAsk,
  onCaregiverAnswer,
  onUndo,
}: Pick<ProposalViewProps, "pending" | "onRefresh" | "onAsk" | "onCaregiverAnswer" | "onUndo"> & {
  name: string;
  askedAt: string | null;
}) {
  return (
    <Card>
      <CardContent className="flex flex-col gap-4 py-5">
        <p>
          Hai scelto <strong>{name}</strong>. Prima di avvisare la famiglia, chiedile se è
          disponibile.
        </p>
        {askedAt ? (
          <p className="rounded-lg border bg-muted/40 px-3.5 py-2.5 text-sm">
            Email inviata il {ASKED_AT.format(new Date(askedAt))}. Non ha ancora risposto: il link
            vale 3 giorni. Se ne mandi un&apos;altra, il link precedente smette di funzionare.
          </p>
        ) : null}
        <div className="flex flex-wrap gap-3">
          {askedAt ? (
            <Button type="button" disabled={pending} onClick={onRefresh}>
              Controlla se ha risposto
            </Button>
          ) : null}
          <Button
            type="button"
            variant={askedAt ? "outline" : "default"}
            disabled={pending}
            onClick={onAsk}
            className="gap-2"
          >
            <Mail className="size-4" aria-hidden="true" />
            {askedAt ? "Invia di nuovo l'email" : "Chiedi per email"}
          </Button>
        </div>
        <div
          role="group"
          aria-label="Risposta al telefono"
          className="flex flex-wrap items-center gap-3"
        >
          <span className="text-sm">L&apos;hai chiamata?</span>
          <Button
            type="button"
            variant="outline"
            disabled={pending}
            onClick={() => onCaregiverAnswer(true)}
          >
            Ha detto di sì
          </Button>
          <Button
            type="button"
            variant="outline"
            disabled={pending}
            onClick={() => onCaregiverAnswer(false)}
          >
            Ha detto di no
          </Button>
        </div>
        <div>
          <Button type="button" variant="ghost" disabled={pending} onClick={onUndo}>
            Cambia scelta
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

/** One draft per proposal sent, so the note of a declined caregiver is not carried over. */
function AnswerCard({
  match,
  channel,
  pending,
  onAnswer,
}: Pick<ProposalViewProps, "match" | "pending" | "onAnswer"> & { channel: ContactChannel }) {
  const [note, setNote] = useStaffDraft(
    `match:${match.id}:answer:${match.sent_at}`,
    match.outcome === "no_answer" ? (match.outcome_note ?? "") : "",
    isString,
  );
  const noteId = useId();
  return (
    <Card>
      <CardContent className="flex flex-col gap-3 py-5">
        <p>
          Proposta inviata per {channelLabel[channel]}
          {match.outcome === "no_answer" ? ". Ancora nessuna risposta." : "."} Cosa ha risposto la
          famiglia?
        </p>
        <Label htmlFor={noteId}>Nota interna (facoltativa)</Label>
        <textarea
          id={noteId}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          maxLength={2000}
          rows={2}
          className="w-full rounded-md border bg-background px-3 py-2 text-sm focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none"
        />
        <p className="text-xs text-muted-foreground">
          La vede solo lo staff: non scrivere dati sulla salute.
        </p>
        <div className="flex flex-wrap gap-3">
          {(["accepted", "declined", "no_answer"] as const).map((outcome) => (
            <Button
              key={outcome}
              type="button"
              variant={outcome === "accepted" ? "default" : "outline"}
              disabled={pending}
              onClick={() => onAnswer(outcome, note)}
            >
              {outcomeLabel[outcome]}
            </Button>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}

interface CandidateCardProps {
  candidate: MatchCandidateOut;
  choosing: boolean;
  declined: boolean;
  /** She said no to this request. The operator can still ask her again. */
  unavailable: boolean;
  checked: boolean;
  onChoose: () => void;
}

function CandidateCard({
  candidate,
  choosing,
  declined,
  unavailable,
  checked,
  onChoose,
}: CandidateCardProps) {
  const radioId = useId();
  const distance = formatDistance(candidate.distance_km);
  return (
    <Card
      className={cn(
        "h-full",
        checked && "ring-2 ring-primary",
        declined && "border-2 border-dashed ring-0",
      )}
    >
      <CardHeader className="gap-1">
        <p className="text-sm text-muted-foreground">{candidate.rank}ª proposta</p>
        <CardTitle>
          <h2 className="text-lg">{candidate.caregiver_display_name}</h2>
        </CardTitle>
        <p className="text-4xl font-semibold tabular-nums">
          {formatPercent(candidate.score_percent)}%
          <span className="sr-only"> di compatibilità</span>
        </p>
        <p className="text-sm text-muted-foreground">
          Compatibilità{distance ? ` · a ${distance}` : ""}
        </p>
        {declined ? <p className="text-sm font-medium">Non accettata dalla famiglia</p> : null}
        {unavailable && !declined ? (
          <p className="text-sm font-medium">Ha detto di no a questa richiesta</p>
        ) : null}
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <div role="group" aria-label="Punteggi per criterio">
          <ul className="flex flex-col gap-1.5">
            {CRITERIA.filter((c) => candidate.criterion_scores[c.key]).map((criterion) => {
              const score = candidate.criterion_scores[criterion.key];
              return (
                <li key={criterion.key}>
                  <details className="group rounded-md">
                    <summary className="flex cursor-pointer list-none items-center gap-2 rounded-md text-sm focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none">
                      <span className="w-40 shrink-0 truncate">{criterion.label}</span>
                      <span className="flex flex-1 gap-0.5" aria-hidden="true">
                        {[1, 2, 3, 4, 5].map((n) => (
                          <span
                            key={n}
                            className={cn(
                              "h-2 flex-1 rounded-sm",
                              n <= score.score ? "bg-primary" : "bg-muted",
                            )}
                          />
                        ))}
                      </span>
                      <span className="w-8 text-right tabular-nums">
                        {score.score}/5<span className="sr-only">, mostra il motivo</span>
                      </span>
                    </summary>
                    <p className="mt-1 pl-1 text-sm text-muted-foreground">{score.reason}</p>
                  </details>
                </li>
              );
            })}
          </ul>
        </div>
        <div role="group" aria-label="Punti di forza">
          <h3 className="mb-1 text-sm font-medium">Punti di forza</h3>
          <ul className="flex flex-col gap-1">
            {candidate.strengths.map((s) => (
              <li key={s} className="rounded-md bg-emerald-50 px-2 py-1 text-sm text-emerald-950">
                {s}
              </li>
            ))}
          </ul>
        </div>
        <div role="group" aria-label="Punti deboli">
          <h3 className="mb-1 text-sm font-medium">Punti deboli</h3>
          <ul className="flex flex-col gap-1">
            {candidate.weaknesses.map((w) => (
              <li key={w} className="rounded-md bg-amber-50 px-2 py-1 text-sm text-amber-950">
                {w}
              </li>
            ))}
          </ul>
        </div>
        {choosing ? (
          <div className="flex items-center gap-2">
            <input
              id={radioId}
              type="radio"
              name="candidate"
              className="size-4"
              checked={checked}
              disabled={declined}
              onChange={onChoose}
            />
            <Label htmlFor={radioId}>Scegli {candidate.caregiver_display_name}</Label>
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}

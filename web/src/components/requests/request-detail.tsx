"use client";

import Link from "next/link";
import { useState } from "react";
import { CheckCircle2, Phone, Search, ShieldCheck } from "lucide-react";
import { toast } from "sonner";

import { BackLink } from "@/components/staff/back-link";
import { MonthlyCost } from "@/components/cost/monthly-cost";
import { PersonalDataCard } from "@/components/staff/personal-data";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { api, toApiError, unwrap, useApi, useApiMutation, type components } from "@/lib/api/client";
import { requestStatusLabel } from "@/lib/labels";
import { cn } from "@/lib/utils";

import { CloseRequest } from "./close-request";
import { ReplacementCard } from "./replacement-card";
import { RequestDiary } from "./request-diary";
import {
  availabilityTypeLabel,
  buildRequestHighlights,
  dietLabel,
  formatDateIt,
  formatDateTimeIt,
  formatRequestAge,
  formatTimeRange,
  formatWeekdays,
  functionalNeedLabel,
  genderLabel,
  languageLabel,
  staffAddress,
  relationshipLabel,
  shortRequestCode,
  statusBadgeClassName,
  type CareRequestOut,
  type CareRequestSummary,
} from "./labels";

type MatchStarted = components["schemas"]["MatchStarted"];

interface LocalOverride {
  requestId: string;
  status?: CareRequestOut["status"];
  consentConfirmedAt?: string;
  startedMatch?: MatchStarted;
}

export interface RequestDetailProps {
  requestId: string;
}

export function RequestDetail({ requestId }: RequestDetailProps) {
  const [override, setOverride] = useState<LocalOverride | null>(null);
  const [statusAnnouncement, setStatusAnnouncement] = useState<string>("");
  const [conflictNotice, setConflictNotice] = useState<string | null>(null);

  const {
    data: fetchedRequest,
    error,
    isLoading,
    refetch,
  } = useApi<CareRequestOut>(
    async (signal) =>
      unwrap(
        await api.GET("/requests/{request_id}", {
          params: { path: { request_id: requestId } },
          signal,
        }),
      ),
    [requestId],
  );

  const activeOverride = override?.requestId === requestId ? override : null;
  const request: CareRequestOut | null = fetchedRequest
    ? {
        ...fetchedRequest,
        status: activeOverride?.status ?? fetchedRequest.status,
        consent_confirmed_at:
          activeOverride?.consentConfirmedAt ?? fetchedRequest.consent_confirmed_at,
      }
    : null;
  const startedMatch = activeOverride?.startedMatch ?? null;

  // Runs already saved, newest first: the way back to a proposal opened on an earlier visit.
  const fetchedStatus = fetchedRequest?.status;
  const { data: savedMatches, error: savedMatchesError } = useApi(
    async (signal) =>
      unwrap(
        await api.GET("/requests/{request_id}/matches", {
          params: { path: { request_id: requestId } },
          signal,
        }),
      ),
    [requestId, fetchedStatus],
    { enabled: fetchedStatus !== undefined && fetchedStatus !== "submitted" },
  );
  // The proposal the family is considering, or accepted, wins over a later run.
  const savedMatch =
    savedMatches?.find((m) => m.sent_at !== null && m.outcome !== "declined") ?? savedMatches?.[0];

  const consentMutation = useApiMutation<void, CareRequestSummary>(async () =>
    unwrap(
      await api.POST("/requests/{request_id}/consent-confirmation", {
        params: { path: { request_id: requestId } },
      }),
    ),
  );

  const matchMutation = useApiMutation<void, MatchStarted>(async () =>
    unwrap(
      await api.POST("/requests/{request_id}/matches", {
        params: { path: { request_id: requestId } },
      }),
    ),
  );

  /** Someone else moved the request on (409): reload it instead of offering an action that cannot work. */
  function handleActionError(err: unknown, reset: () => void) {
    const apiError = toApiError(err);
    if (apiError.status !== 409) {
      toast.error(apiError.message);
      return;
    }
    reset();
    setOverride(null);
    setConflictNotice(
      "Nel frattempo la richiesta è cambiata, forse per l'intervento di un collega. Ora vedi lo stato aggiornato.",
    );
    refetch();
  }

  async function handleConfirmConsent() {
    matchMutation.reset();
    setConflictNotice(null);
    try {
      const summary = await consentMutation.mutate(undefined);
      const confirmedAt = new Date().toISOString();
      setOverride((prev) => ({
        ...(prev?.requestId === requestId ? prev : { requestId }),
        status: summary.status,
        consentConfirmedAt: request?.consent_confirmed_at ?? confirmedAt,
      }));
      const message = "Consenso confermato. La richiesta è ora in lavorazione.";
      setStatusAnnouncement(message);
      toast.success(message);
    } catch (err: unknown) {
      handleActionError(err, consentMutation.reset);
    }
  }

  async function handleStartMatch() {
    consentMutation.reset();
    setConflictNotice(null);
    try {
      const started = await matchMutation.mutate(undefined);
      setOverride((prev) => ({
        ...(prev?.requestId === requestId ? prev : { requestId }),
        status: "matching",
        startedMatch: started,
      }));
      const message = "Ricerca badanti avviata.";
      setStatusAnnouncement(message);
      toast.success(message);
    } catch (err: unknown) {
      handleActionError(err, matchMutation.reset);
    }
  }

  function handleClosed(summary: CareRequestSummary) {
    setConflictNotice(null);
    setOverride((prev) => ({
      ...(prev?.requestId === requestId ? prev : { requestId }),
      status: summary.status,
      startedMatch: undefined,
    }));
    const message = summary.status === "cancelled" ? "Richiesta annullata." : "Richiesta chiusa.";
    setStatusAnnouncement(message);
    toast.success(message);
  }

  if (isLoading) {
    return (
      <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
        <p className="text-base text-muted-foreground">Caricamento dettaglio richiesta...</p>
      </main>
    );
  }

  if (error || !request) {
    const isNotFound = error?.status === 404;
    return (
      <main className="mx-auto w-full max-w-6xl space-y-4 px-4 py-8 sm:px-6">
        <BackLink href="/operatore">Torna alle richieste</BackLink>
        <Card>
          <CardHeader>
            <CardTitle>
              <h1 className="text-xl font-bold">
                {isNotFound ? "Richiesta non trovata" : "Impossibile caricare la richiesta"}
              </h1>
            </CardTitle>
            <CardDescription role="alert" className="text-base text-destructive">
              {isNotFound
                ? "La richiesta indicata non esiste o non è più disponibile."
                : (error?.message ?? "Si è verificato un errore durante il caricamento.")}
            </CardDescription>
          </CardHeader>
          <CardFooter className="gap-3">
            {!isNotFound ? (
              <Button type="button" onClick={refetch} size="lg" className="h-9">
                Riprova
              </Button>
            ) : null}
            <Button variant="outline" asChild size="lg" className="h-9">
              <Link href="/operatore">Torna all&apos;elenco</Link>
            </Button>
          </CardFooter>
        </Card>
      </main>
    );
  }

  const code = shortRequestCode(request.id);
  const highlights = buildRequestHighlights(request);
  const timeRange = formatTimeRange(request.schedule.start_time, request.schedule.end_time);
  const canConfirmConsent = request.status === "submitted";
  const canStartMatch = request.status === "in_review" || request.status === "proposed";
  const actionError = consentMutation.error ?? matchMutation.error;
  const matchHintId = "start-match-hint";

  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
      <div className="mb-4">
        <BackLink href="/operatore">Torna alle richieste</BackLink>
      </div>

      <header className="flex flex-wrap items-start justify-between gap-4 border-b border-border pb-5">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-2xl font-bold tracking-tight text-foreground">
              Richiesta <span className="font-mono">#{code}</span>
            </h1>
            <Badge
              variant="outline"
              className={cn("h-6 px-2.5", statusBadgeClassName(request.status))}
            >
              {requestStatusLabel[request.status]}
            </Badge>
            {request.requester.prefers_phone_call ? (
              <Badge
                variant="outline"
                className="h-6 border-amber-400 bg-amber-50 px-2.5 text-amber-950"
              >
                <Phone className="size-3.5" aria-hidden="true" />
                <span>Chiamare</span>
              </Badge>
            ) : null}
          </div>
          <p className="mt-1.5 text-sm text-muted-foreground">
            Ricevuta il{" "}
            <time dateTime={request.created_at}>{formatDateTimeIt(request.created_at)}</time> (
            {formatRequestAge(request.created_at)})
          </p>
        </div>
      </header>

      <div aria-live="polite" className="sr-only">
        {statusAnnouncement}
      </div>

      {/* Consent & Matching action block */}
      <Card className="mt-6 border-primary/20">
        <CardHeader>
          <CardTitle>
            <h2 className="flex items-center gap-2 text-lg font-semibold">
              <ShieldCheck className="size-5 text-primary" aria-hidden="true" />
              <span>Consenso dati sulla salute e ricerca badanti</span>
            </h2>
          </CardTitle>
          <CardDescription className="text-sm">
            Consenso dichiarato dalla famiglia nel modulo il{" "}
            <time dateTime={request.consent_declared_at}>
              {formatDateTimeIt(request.consent_declared_at)}
            </time>
            .
          </CardDescription>
        </CardHeader>

        <CardContent className="space-y-4">
          {request.consent_confirmed_at ? (
            <p className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-sm text-emerald-950">
              <CheckCircle2 className="size-4 shrink-0" aria-hidden="true" />
              <span>
                Consenso confermato al telefono il{" "}
                <time dateTime={request.consent_confirmed_at}>
                  {formatDateTimeIt(request.consent_confirmed_at)}
                </time>
                .
              </span>
            </p>
          ) : (
            <p className="rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-sm text-amber-950">
              Prima di avviare la ricerca, contatta la famiglia e conferma il consenso al
              trattamento dei dati sulla salute (art. 9 GDPR).
            </p>
          )}

          {actionError ? (
            <p
              role="alert"
              className="rounded-lg border border-destructive/30 bg-destructive/10 px-3.5 py-2.5 text-sm text-destructive"
            >
              {actionError.message}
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

          {startedMatch ? (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-sky-200 bg-sky-50 px-3.5 py-2.5 text-sm text-sky-950">
              <span>Ricerca badanti avviata: elaborazione in coda.</span>
              <Button variant="outline" size="sm" asChild className="h-8 bg-background">
                <Link
                  href={`/operatore/richieste/${request.id}/match/${startedMatch.match_id}?job=${startedMatch.job_id}`}
                >
                  Apri scheda proposta
                </Link>
              </Button>
            </div>
          ) : savedMatch ? (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-sky-200 bg-sky-50 px-3.5 py-2.5 text-sm text-sky-950">
              <span>Ricerca avviata il {formatDateTimeIt(savedMatch.created_at)}.</span>
              <Button variant="outline" size="sm" asChild className="h-8 bg-background">
                <Link href={`/operatore/richieste/${request.id}/match/${savedMatch.id}`}>
                  Apri scheda proposta
                </Link>
              </Button>
            </div>
          ) : savedMatchesError ? (
            <p role="alert" className="text-sm text-destructive">
              Non riesco a caricare le proposte già avviate. Ricarica la pagina.
            </p>
          ) : null}

          <div className="flex flex-wrap items-center gap-3">
            {canConfirmConsent ? (
              <Button
                type="button"
                size="lg"
                className="h-auto min-h-10 max-w-full gap-2 px-4 py-2 whitespace-normal"
                onClick={() => void handleConfirmConsent()}
                disabled={consentMutation.isPending || matchMutation.isPending}
              >
                <CheckCircle2 className="size-4" aria-hidden="true" />
                <span>
                  {consentMutation.isPending
                    ? "Conferma in corso..."
                    : "Confermo il consenso raccolto al telefono"}
                </span>
              </Button>
            ) : null}

            <Button
              type="button"
              variant={canConfirmConsent ? "outline" : "default"}
              size="lg"
              className="h-10 gap-2 px-4"
              onClick={() => void handleStartMatch()}
              disabled={!canStartMatch || matchMutation.isPending || consentMutation.isPending}
              aria-describedby={!canStartMatch ? matchHintId : undefined}
            >
              <Search className="size-4" aria-hidden="true" />
              <span>{matchMutation.isPending ? "Avvio ricerca..." : "Trova badanti"}</span>
            </Button>
          </div>

          {!canStartMatch ? (
            <p id={matchHintId} className="text-xs text-muted-foreground">
              {request.status === "submitted"
                ? "Il pulsante «Trova badanti» si attiva dopo la conferma del consenso telefonico."
                : request.status === "matching"
                  ? "Una ricerca badanti è già in corso per questa richiesta."
                  : `La ricerca non è avviabile nello stato "${requestStatusLabel[request.status]}".`}
            </p>
          ) : null}
        </CardContent>
      </Card>

      {/* Punti salienti */}
      <Card className="mt-6">
        <CardHeader>
          <CardTitle>
            <h2 className="text-lg font-semibold">Punti salienti</h2>
          </CardTitle>
          <CardDescription className="text-sm">
            Riepilogo in italiano semplice dei bisogni e delle preferenze principali.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <ul className="list-disc space-y-2 pl-5 text-sm leading-relaxed wrap-anywhere text-foreground">
            {highlights.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </CardContent>
      </Card>

      {request.cost && (
        <Card className="mt-6">
          <CardHeader>
            <CardTitle>
              <h2 className="text-lg font-semibold">Costo indicativo per la famiglia</h2>
            </CardTitle>
          </CardHeader>
          <CardContent>
            <MonthlyCost cost={request.cost} showLines className="text-base" />
          </CardContent>
        </Card>
      )}

      {/* Schedule & Requester grid */}
      <div className="mt-6 grid gap-6 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>
              <h2 className="text-lg font-semibold">Orario e periodo</h2>
            </CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="grid grid-cols-1 gap-3 text-sm sm:grid-cols-2">
              <div>
                <dt className="text-muted-foreground">Tipo di assistenza</dt>
                <dd className="mt-0.5 font-medium">{availabilityTypeLabel[request.care_type]}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Giorni</dt>
                <dd className="mt-0.5 font-medium">{formatWeekdays(request.schedule.weekdays)}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Fascia oraria</dt>
                <dd className="mt-0.5 font-medium">
                  {timeRange ?? (request.care_type === "live_in" ? "Convivenza" : "Non indicata")}
                </dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Data di inizio</dt>
                <dd className="mt-0.5 font-medium">{formatDateIt(request.period.start)}</dd>
              </div>
              <div className="sm:col-span-2">
                <dt className="text-muted-foreground">Data di fine</dt>
                <dd className="mt-0.5 font-medium">
                  {request.period.end ? formatDateIt(request.period.end) : "A tempo indeterminato"}
                </dd>
              </div>
            </dl>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>
              <h2 className="text-lg font-semibold">Richiedente</h2>
            </CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="grid grid-cols-1 gap-3 text-sm sm:grid-cols-2">
              <div>
                <dt className="text-muted-foreground">Nome e cognome</dt>
                <dd className="mt-0.5 font-medium">
                  {request.requester.first_name} {request.requester.last_name}
                </dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Relazione</dt>
                <dd className="mt-0.5 font-medium">
                  {relationshipLabel[request.requester.relationship_to_recipient]}
                </dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Email</dt>
                <dd className="mt-0.5 break-all font-medium">
                  <a
                    href={`mailto:${request.requester.email}`}
                    className="text-primary underline-offset-4 hover:underline"
                  >
                    {request.requester.email}
                  </a>
                </dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Telefono</dt>
                <dd className="mt-0.5 font-medium">
                  {request.requester.phone ? (
                    <a
                      href={`tel:${request.requester.phone.replace(/\s+/g, "")}`}
                      className="text-primary underline-offset-4 hover:underline"
                    >
                      {request.requester.phone}
                    </a>
                  ) : (
                    <span className="text-muted-foreground">Non indicato</span>
                  )}
                </dd>
              </div>
              <div className="sm:col-span-2">
                <dt className="text-muted-foreground">Preferenza di contatto</dt>
                <dd className="mt-0.5 font-medium">
                  {request.requester.prefers_phone_call
                    ? "Preferisce essere chiamato al telefono"
                    : "Email o telefono"}
                </dd>
              </div>
            </dl>
          </CardContent>
        </Card>
      </div>

      {/* Care recipient & preferences */}
      <Card className="mt-6">
        <CardHeader>
          <CardTitle>
            <h2 className="text-lg font-semibold">Persona assistita e preferenze</h2>
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-5 text-sm">
          <dl className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div>
              <dt className="text-muted-foreground">Nome</dt>
              <dd className="mt-0.5 font-medium">{request.care_recipient.first_name}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Anno di nascita</dt>
              <dd className="mt-0.5 font-medium">{request.care_recipient.birth_year}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">
                {request.care_recipient.address ? "Indirizzo" : "Comune"}
              </dt>
              <dd className="mt-0.5 font-medium wrap-anywhere">
                {staffAddress(request.care_recipient.address, request.municipality_name)}
              </dd>
            </div>
          </dl>

          <div>
            <h3 className="text-sm font-medium text-muted-foreground">Bisogni di assistenza</h3>
            <ul className="mt-2 flex flex-wrap gap-2">
              {request.care_recipient.functional_needs.map((need) => (
                <li key={need}>
                  <Badge variant="secondary" className="h-6 px-2.5 text-xs">
                    {functionalNeedLabel[need]}
                  </Badge>
                </li>
              ))}
            </ul>
          </div>

          <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div>
              <dt className="text-muted-foreground">Lingue</dt>
              <dd className="mt-0.5 font-medium">
                {request.care_recipient.languages.map(languageLabel).join(", ")}
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Dieta</dt>
              <dd className="mt-0.5 font-medium">
                {request.care_recipient.diet && request.care_recipient.diet.length > 0
                  ? request.care_recipient.diet.map((d) => dietLabel[d]).join(", ")
                  : "Nessuna dieta particolare"}
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Abitudini in cucina</dt>
              <dd className="mt-0.5 font-medium">
                {request.care_recipient.cooking_habits?.trim() || "Non indicate"}
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Pratiche religiose da rispettare</dt>
              <dd className="mt-0.5 font-medium">
                {request.care_recipient.religious_practices_to_respect?.trim() ||
                  "Nessuna indicata"}
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Animali in casa</dt>
              <dd className="mt-0.5 font-medium">
                {request.care_recipient.pets_at_home ? "Sì" : "No"}
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Fumo consentito</dt>
              <dd className="mt-0.5 font-medium">
                {request.care_recipient.smoking_ok ? "Sì" : "No"}
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Stanza privata disponibile</dt>
              <dd className="mt-0.5 font-medium">
                {request.private_room_available === null
                  ? "Non applicabile"
                  : request.private_room_available
                    ? "Sì"
                    : "No"}
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Patente richiesta</dt>
              <dd className="mt-0.5 font-medium">{request.needs_driver ? "Sì" : "No"}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Preferenza per la cura intima</dt>
              <dd className="mt-0.5 font-medium">
                {request.intimate_care_gender_preference
                  ? genderLabel[request.intimate_care_gender_preference]
                  : "Nessuna preferenza"}
              </dd>
            </div>
          </dl>
        </CardContent>
      </Card>

      {/* Free text in a quoted box */}
      <Card className="mt-6">
        <CardHeader>
          <CardTitle>
            <h2 className="text-lg font-semibold">Note libere della famiglia</h2>
          </CardTitle>
          <CardDescription className="text-sm">
            Testo scritto direttamente dal richiedente nel modulo.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {request.free_text?.trim() ? (
            <blockquote className="rounded-lg border-l-4 border-primary bg-muted/50 px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap break-words text-foreground">
              {request.free_text}
            </blockquote>
          ) : (
            <p className="text-sm text-muted-foreground">
              Nessuna nota aggiuntiva inserita dalla famiglia.
            </p>
          )}
        </CardContent>
      </Card>

      <ReplacementCard request={request} />

      <RequestDiary requestId={requestId} refreshKey={request.status} />

      <CloseRequest
        key={request.status}
        requestId={requestId}
        status={request.status}
        onClosed={handleClosed}
        onError={(err) => handleActionError(err, () => {})}
      />
      <div className="mt-6">
        <PersonalDataCard
          kind="request"
          id={requestId}
          blocked={
            request.status === "closed" || request.status === "cancelled"
              ? undefined
              : "Per cancellare i dati, prima chiudi la richiesta."
          }
        />
      </div>
    </main>
  );
}

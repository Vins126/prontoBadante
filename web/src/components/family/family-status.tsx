"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Check, Mail, RefreshCw } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, isUnauthorizedError, toApiError, unwrap, unwrapVoid } from "@/lib/api/client";
import { requestStatusLabel } from "@/lib/labels";

import { CancelRequest } from "./cancel-request";
import { REQUEST_STATUS_DESCRIPTION, STATUS_TIMELINE_ORDER } from "./labels";
import { ProposalReply } from "./proposal-reply";
import type { FamilyRequestView } from "./types";
import { isValidEmail } from "./validation";

type ViewState =
  | { kind: "loading" }
  | { kind: "ready"; request: FamilyRequestView }
  | { kind: "need_link"; linkRejected: boolean }
  | { kind: "error"; message: string };

const DATE_FORMAT = new Intl.DateTimeFormat("it-IT", {
  dateStyle: "long",
  timeStyle: "short",
  timeZone: "Europe/Rome",
});

const COOKIES_BLOCKED =
  "Il link è valido, ma il browser blocca i cookie che servono per mostrare la richiesta. Attiva i cookie per questo sito e premi Riprova, oppure apri il link con un altro browser.";

/** Reads the personal token and removes it from the address bar and the browser history. */
function takeTokenFromUrl(): string | null {
  const url = new URL(window.location.href);
  const token = url.searchParams.get("token");
  if (token === null) return null;
  url.searchParams.delete("token");
  window.history.replaceState(window.history.state, "", `${url.pathname}${url.search}`);
  return token.trim() || null;
}

async function fetchStatus(token: string | null): Promise<ViewState> {
  let linkAccepted = false;
  try {
    if (token) {
      unwrapVoid(await api.POST("/family/session", { body: { token } }));
      linkAccepted = true;
    }
    return { kind: "ready", request: unwrap(await api.GET("/family/request")) };
  } catch (err: unknown) {
    // A valid link without a session: the browser refused the cookie. A new link would not help.
    if (isUnauthorizedError(err) && linkAccepted) {
      return { kind: "error", message: COOKIES_BLOCKED };
    }
    if (isUnauthorizedError(err)) return { kind: "need_link", linkRejected: token !== null };
    return { kind: "error", message: toApiError(err).message };
  }
}

export function FamilyStatus() {
  const [view, setView] = useState<ViewState>({ kind: "loading" });
  // Kept in memory only, so "Riprova" works after a network error.
  const tokenRef = useRef<string | null>(null);

  const load = useCallback(async () => {
    setView(await fetchStatus(tokenRef.current));
  }, []);

  useEffect(() => {
    tokenRef.current = takeTokenFromUrl() ?? tokenRef.current;
    let active = true;
    void fetchStatus(tokenRef.current).then((next) => {
      if (active) setView(next);
    });
    return () => {
      active = false;
    };
  }, []);

  function handleReload() {
    setView({ kind: "loading" });
    void load();
  }

  if (view.kind === "loading") {
    return (
      <p role="status" className="text-lg text-foreground">
        Stiamo cercando la tua richiesta...
      </p>
    );
  }

  if (view.kind === "error") {
    return (
      <Card className="border-2 border-border bg-card">
        <CardContent className="flex flex-col gap-5 p-6 sm:p-8">
          <p role="alert" className="text-lg font-bold text-red-900">
            {view.message}
          </p>
          <Button
            type="button"
            onClick={handleReload}
            className="min-h-14 self-start px-6 text-lg font-bold"
          >
            <RefreshCw className="size-5" aria-hidden="true" />
            Riprova
          </Button>
        </CardContent>
      </Card>
    );
  }

  if (view.kind === "need_link") return <NewLinkForm linkRejected={view.linkRejected} />;

  return (
    <StatusCard
      request={view.request}
      onReload={handleReload}
      onChange={(request) => setView({ kind: "ready", request })}
    />
  );
}

function StatusCard({
  request,
  onReload,
  onChange,
}: {
  request: FamilyRequestView;
  onReload: () => void;
  onChange: (request: FamilyRequestView) => void;
}) {
  const canCancel = request.status === "submitted" || request.status === "in_review";
  const currentIndex = STATUS_TIMELINE_ORDER.indexOf(request.status);
  return (
    <Card className="border-2 border-border bg-card">
      <CardContent className="flex flex-col gap-6 p-6 sm:p-8">
        <div className="flex flex-col gap-2" aria-live="polite">
          <h2 className="text-2xl font-bold text-foreground">{request.status_label_it}</h2>
          <p className="text-lg leading-relaxed text-foreground">
            {REQUEST_STATUS_DESCRIPTION[request.status]}
          </p>
          <p className="text-base text-muted-foreground">
            Ultimo aggiornamento:{" "}
            <time dateTime={request.updated_at}>
              {DATE_FORMAT.format(new Date(request.updated_at))}
            </time>
          </p>
        </div>

        {request.status === "outcome_sent" && (
          <ProposalReply onAnswered={onChange} onReload={onReload} />
        )}

        {currentIndex >= 0 && (
          <ol aria-label="Passaggi della richiesta" className="flex flex-col gap-3">
            {STATUS_TIMELINE_ORDER.map((status, index) => {
              const isCurrent = index === currentIndex;
              const isDone = index < currentIndex;
              return (
                <li
                  key={status}
                  aria-current={isCurrent ? "step" : undefined}
                  className={`flex min-h-12 items-center gap-3 rounded-xl border-2 px-4 py-2 text-lg ${
                    isCurrent ? "border-brand bg-accent font-bold" : "border-border"
                  }`}
                >
                  <span
                    aria-hidden="true"
                    className={`flex size-7 shrink-0 items-center justify-center rounded-full border-2 text-base ${
                      isDone || isCurrent
                        ? "border-brand bg-brand text-white"
                        : "border-input bg-white"
                    }`}
                  >
                    {isDone ? <Check className="size-4" /> : index + 1}
                  </span>
                  <span>
                    {requestStatusLabel[status]}
                    {isDone && <span className="sr-only"> (fatto)</span>}
                  </span>
                </li>
              );
            })}
          </ol>
        )}

        <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap">
          <Button
            type="button"
            variant="outline"
            onClick={onReload}
            className="min-h-14 px-6 text-lg font-bold"
          >
            <RefreshCw className="size-5" aria-hidden="true" />
            Aggiorna
          </Button>
          {canCancel && <CancelRequest onCancelled={onChange} onConflict={onReload} />}
        </div>
      </CardContent>
    </Card>
  );
}

function NewLinkForm({ linkRejected }: { linkRejected: boolean }) {
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSending, setIsSending] = useState(false);
  const [sent, setSent] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isSending) return;
    const value = email.trim();
    if (!isValidEmail(value)) {
      setError("Inserisci un indirizzo email valido, per esempio nome@esempio.org.");
      inputRef.current?.focus();
      return;
    }
    setError(null);
    setIsSending(true);
    try {
      unwrapVoid(await api.POST("/family/magic-link", { body: { email: value } }));
      setSent(true);
    } catch (err: unknown) {
      setError(toApiError(err).message);
    } finally {
      setIsSending(false);
    }
  }

  return (
    <Card className="border-2 border-border bg-card">
      <CardContent className="flex flex-col gap-6 p-6 sm:p-8">
        <div className="flex flex-col gap-2">
          <h2 className="text-2xl font-bold text-foreground">
            {linkRejected ? "Questo link non è più valido" : "Ricevi il link personale"}
          </h2>
          <p className="text-lg leading-relaxed text-foreground">
            Scrivi l&apos;email che hai usato per la richiesta: ti mandiamo un nuovo link per vedere
            a che punto siamo. Non serve una password.
          </p>
        </div>

        {sent ? (
          <p
            role="status"
            className="rounded-xl border-2 border-brand bg-accent p-4 text-lg text-foreground"
          >
            Se c&apos;è una richiesta aperta con questa email, riceverai il link tra pochi minuti.
            Controlla anche la posta indesiderata.
          </p>
        ) : (
          <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-5">
            <div className="flex flex-col gap-2">
              <Label htmlFor="status-email" className="text-lg font-bold text-foreground">
                La tua email
              </Label>
              <Input
                ref={inputRef}
                id="status-email"
                name="email"
                type="email"
                autoComplete="email"
                autoCapitalize="none"
                spellCheck={false}
                maxLength={254}
                required
                value={email}
                onChange={(e) => {
                  setEmail(e.target.value);
                  setError(null);
                }}
                aria-invalid={error ? "true" : "false"}
                aria-describedby={error ? "status-email-error" : undefined}
                className="min-h-14 px-4 text-lg"
              />
              {error && (
                <p
                  id="status-email-error"
                  role="alert"
                  className="text-base font-medium text-red-800"
                >
                  {error}
                </p>
              )}
            </div>
            <Button
              type="submit"
              disabled={isSending}
              className="min-h-14 self-start px-6 text-lg font-bold"
            >
              <Mail className="size-5" aria-hidden="true" />
              {isSending ? "Invio in corso..." : "Mandami il link"}
            </Button>
          </form>
        )}

        <p className="text-lg text-foreground">
          Non hai ancora inviato una richiesta?{" "}
          <Link href="/richiesta" className="font-bold text-brand underline underline-offset-4">
            Compila il questionario
          </Link>
        </p>
      </CardContent>
    </Card>
  );
}

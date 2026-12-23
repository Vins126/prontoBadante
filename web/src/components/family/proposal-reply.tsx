"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";

import {
  AVAILABILITY_TYPE_LABELS,
  formatDateIt,
  formatTimeRange,
  formatWeekdays,
} from "@/components/caregiver/labels";
import { MonthlyCost } from "@/components/cost/monthly-cost";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, toApiError, unwrap, unwrapVoid, type components } from "@/lib/api/client";

import type { FamilyRequestView } from "./types";

type Proposal = components["schemas"]["FamilyProposalOut"];
type Answer = components["schemas"]["FamilyAnswerIn"]["answer"];
type View = { kind: "closed" } | { kind: "code" } | { kind: "open"; proposal: Proposal };

const BIG_BUTTON = "h-auto min-h-14 px-4 py-2 text-lg font-bold whitespace-normal";
const OTHER_CODE_MESSAGE = "Codice sbagliato o scaduto. Controlla i numeri o chiedine un altro.";

interface ProposalReplyProps {
  /** The request after a "no": the operator is looking again. */
  onAnswered: (request: FamilyRequestView) => void;
  /** The proposal or the session is gone: show where the request is now. */
  onReload: () => void;
}

/** Proposal and answer, only after the one-time code sent by email (#105). */
export function ProposalReply({ onAnswered, onReload }: ProposalReplyProps) {
  const [view, setView] = useState<View>({ kind: "closed" });
  const [code, setCode] = useState("");
  const [asking, setAsking] = useState<Answer | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const headingRef = useRef<HTMLHeadingElement>(null);
  const accepted = view.kind === "open" && view.proposal.accepted_at !== null;

  useEffect(() => {
    if (view.kind !== "closed") headingRef.current?.focus();
  }, [view.kind, asking, accepted]);

  async function run(action: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await action();
    } catch (err: unknown) {
      const problem = toApiError(err);
      const wrongCode = problem.status === 401 && /otp/i.test(problem.detail ?? "");
      if (wrongCode) setError(OTHER_CODE_MESSAGE);
      else if ([401, 404, 409].includes(problem.status)) onReload();
      else setError(problem.message);
    } finally {
      setBusy(false);
    }
  }

  const loadProposal = async () =>
    setView({ kind: "open", proposal: unwrap(await api.GET("/family/request/proposal")) });

  const sendCode = async () => {
    unwrapVoid(await api.POST("/family/otp"));
    setCode("");
    setView({ kind: "code" });
  };

  const open = () =>
    run(async () => {
      try {
        await loadProposal();
      } catch (err: unknown) {
        // No code entered yet in this browser.
        if (toApiError(err).status !== 403) throw err;
        await sendCode();
      }
    });

  const resend = () =>
    run(async () => {
      await sendCode();
      setNotice("Ti abbiamo mandato un nuovo codice. Quello di prima non vale più.");
    });

  function verify(event: FormEvent) {
    event.preventDefault();
    const digits = code.replace(/\s/g, "");
    if (!/^\d{6}$/.test(digits)) {
      setError("Il codice ha 6 numeri.");
      return;
    }
    void run(async () => {
      unwrapVoid(await api.POST("/family/otp/verify", { body: { code: digits } }));
      await loadProposal();
    });
  }

  const answer = (value: Answer) =>
    run(async () => {
      const request = unwrap(
        await api.POST("/family/request/proposal/answer", { body: { answer: value } }),
      );
      if (value === "declined") onAnswered(request);
      else await loadProposal();
      setAsking(null);
    });

  const alert = error && (
    <p id="proposal-error" role="alert" className="text-lg font-bold text-red-900">
      {error}
    </p>
  );

  if (view.kind === "closed") {
    return (
      <section className="flex flex-col items-start gap-3 rounded-xl border-2 border-brand bg-accent p-5">
        <h3 className="text-xl font-bold">Abbiamo una proposta per te</h3>
        <p className="text-lg">
          Per proteggere i tuoi dati ti mandiamo un codice per email. Poi puoi leggere la proposta e
          rispondere.
        </p>
        <Button type="button" disabled={busy} onClick={() => void open()} className={BIG_BUTTON}>
          {busy ? "Un momento…" : "Leggi e rispondi"}
        </Button>
        {alert}
      </section>
    );
  }

  if (view.kind === "code") {
    return (
      <form
        onSubmit={verify}
        noValidate
        className="flex flex-col gap-4 rounded-xl border-2 border-brand p-5"
      >
        <h3 ref={headingRef} tabIndex={-1} className="text-xl font-bold outline-none">
          Scrivi il codice che ti abbiamo mandato
        </h3>
        <p id="proposal-code-hint" className="text-lg">
          È nell&apos;email appena arrivata: 6 numeri, validi per 10 minuti. Controlla anche la
          posta indesiderata.
        </p>
        <div className="flex flex-col gap-2">
          <Label htmlFor="proposal-code" className="text-lg font-bold">
            Codice
          </Label>
          <Input
            id="proposal-code"
            inputMode="numeric"
            autoComplete="one-time-code"
            maxLength={12}
            value={code}
            onChange={(event) => {
              setCode(event.target.value);
              setError("");
            }}
            aria-invalid={Boolean(error)}
            aria-describedby={error ? "proposal-code-hint proposal-error" : "proposal-code-hint"}
            className="min-h-14 w-48 px-4 text-2xl tracking-widest"
          />
        </div>
        {alert}
        {notice && (
          <p role="status" className="text-lg font-bold">
            {notice}
          </p>
        )}
        <div className="flex flex-col gap-3 sm:flex-row">
          <Button type="submit" disabled={busy} className={BIG_BUTTON}>
            {busy ? "Un momento…" : "Continua"}
          </Button>
          <Button
            type="button"
            variant="outline"
            disabled={busy}
            onClick={() => void resend()}
            className={BIG_BUTTON}
          >
            Mandami un altro codice
          </Button>
        </div>
      </form>
    );
  }

  const { proposal } = view;
  return (
    <section className="flex flex-col gap-4 rounded-xl border-2 border-brand p-5">
      <h3 ref={headingRef} tabIndex={-1} className="text-2xl font-bold outline-none">
        {accepted
          ? `Hai accettato ${proposal.caregiver_first_name}`
          : asking === "accepted"
            ? `Vuoi accettare ${proposal.caregiver_first_name}?`
            : asking === "declined"
              ? "Vuoi un'altra proposta?"
              : `Ti proponiamo ${proposal.caregiver_first_name}`}
      </h3>

      {accepted && (
        <p className="text-lg font-bold">
          Un operatore ti chiamerà per confermare e organizzare l&apos;inizio. Non devi fare altro.
        </p>
      )}

      {asking === null && (
        <>
          <div>
            <h4 className="text-lg font-bold">Quando è disponibile</h4>
            <ul className="flex flex-col gap-2 text-lg">
              {proposal.availabilities.map((slot, index) => (
                <li key={index}>
                  {AVAILABILITY_TYPE_LABELS[slot.type]}, {formatWeekdays(slot.schedule.weekdays)},{" "}
                  {formatTimeRange(slot.type, slot.schedule.start_time, slot.schedule.end_time)},
                  dal {formatDateIt(slot.period.start)}
                  {slot.period.end ? ` al ${formatDateIt(slot.period.end)}` : ""}
                </li>
              ))}
            </ul>
          </div>
          {proposal.operator_note && (
            <div>
              <h4 className="text-lg font-bold">Nota dell&apos;operatore</h4>
              <p className="text-lg wrap-anywhere whitespace-pre-wrap">{proposal.operator_note}</p>
            </div>
          )}
          {proposal.cost && (
            <div>
              <h4 className="text-lg font-bold">Quanto può costare</h4>
              <MonthlyCost cost={proposal.cost} className="text-lg" />
            </div>
          )}
        </>
      )}

      {asking && !accepted && (
        <p className="text-lg">
          {asking === "accepted"
            ? "Un operatore ti chiamerà per confermare, prima che l'assistenza inizi."
            : `Diremo di no a ${proposal.caregiver_first_name} e un operatore sceglierà un'altra persona.`}
        </p>
      )}
      {alert}

      {!accepted && (
        <div className="flex flex-col gap-3 sm:flex-row">
          {asking ? (
            <>
              <Button
                type="button"
                disabled={busy}
                onClick={() => void answer(asking)}
                className={BIG_BUTTON}
              >
                {busy
                  ? "Un momento…"
                  : asking === "accepted"
                    ? "Sì, accetto"
                    : "Sì, voglio un'altra proposta"}
              </Button>
              <Button
                type="button"
                variant="outline"
                disabled={busy}
                onClick={() => setAsking(null)}
                className={BIG_BUTTON}
              >
                Torna indietro
              </Button>
            </>
          ) : (
            <>
              <Button type="button" onClick={() => setAsking("accepted")} className={BIG_BUTTON}>
                Accetto
              </Button>
              <Button
                type="button"
                variant="outline"
                onClick={() => setAsking("declined")}
                className={BIG_BUTTON}
              >
                Vorrei un&apos;altra proposta
              </Button>
            </>
          )}
        </div>
      )}
    </section>
  );
}

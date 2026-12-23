import { useId, useState } from "react";

import { formatDateIt } from "@/components/requests/labels";
import { isString } from "@/components/staff/drafts";
import { useStaffDraft } from "@/components/staff/use-staff-draft";
import { Button } from "@/components/ui/button";
import {
  API_BASE_URL,
  api,
  ApiError,
  unwrap,
  useApiMutation,
  type components,
} from "@/lib/api/client";

import { qualificationLabel, type Caregiver, type Status } from "./labels";

type Decision = "active" | "suspended" | "rejected";
const conflictMessage = "Lo stato è cambiato. Controlla il profilo aggiornato.";
const actions: Record<Status, { decision: Decision; label: string }[]> = {
  candidate: [
    { decision: "active", label: "Approva" },
    { decision: "rejected", label: "Rifiuta" },
  ],
  active: [{ decision: "suspended", label: "Sospendi" }],
  suspended: [{ decision: "active", label: "Riattiva" }],
  busy: [],
  rejected: [],
};

export function Review({
  profile,
  certified,
  onRefresh,
}: {
  profile: Caregiver;
  /** At least one qualification allows the activation (rule computed by the API). */
  certified: boolean;
  onRefresh: (message: string) => void;
}) {
  const [decision, setDecision] = useState<Decision>();
  const [level, setLevel] = useState("");
  const [note, setNote] = useStaffDraft(`review:${profile.id}:note`, "", isString);
  const missingId = useId();
  const review = useApiMutation(async (body: components["schemas"]["CaregiverReviewIn"]) =>
    unwrap(
      await api.POST("/caregivers/{caregiver_id}/review", {
        params: { path: { caregiver_id: profile.id } },
        body,
      }),
    ),
  );
  const invalidNote = note.includes("\0") || note.length > 2000;
  const ccnl = decision === "active" && (level === "CS" || level === "DS") ? level : undefined;
  const needsLevel = decision === "active" && !ccnl;
  const notCertified = !certified;
  const canActivate = actions[profile.status].some((action) => action.decision === "active");

  async function submit() {
    if (
      !decision ||
      needsLevel ||
      (decision === "active" && notCertified) ||
      invalidNote ||
      review.isPending
    )
      return;
    try {
      await review.mutate({
        decision,
        note: note.trim() || undefined,
        ccnl_level: ccnl,
      });
      setNote(undefined);
      onRefresh("Decisione salvata.");
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) {
        onRefresh(
          error.detail?.startsWith("caregiver has no main qualification")
            ? error.message
            : conflictMessage,
        );
      }
    }
  }

  return (
    <section className="space-y-3">
      <h2 className="text-lg font-bold">Valutazione</h2>
      <p>Livello CCNL attuale: {profile.ccnl_level ?? "non assegnato"}</p>
      {profile.review_note && (
        <p className="whitespace-pre-wrap">
          <strong>Ultima nota:</strong> {profile.review_note}
        </p>
      )}
      {actions[profile.status].length === 0 ? (
        <p>Non sono disponibili altre decisioni per questo stato.</p>
      ) : (
        <form
          className="space-y-3"
          onSubmit={(event) => {
            event.preventDefault();
            void submit();
          }}
        >
          <fieldset disabled={review.isPending} className="space-y-3">
            <legend className="sr-only">Scegli una decisione</legend>
            {canActivate && notCertified && (
              <p id={missingId} className="rounded-lg border border-input bg-muted p-3">
                Per attivarla serve almeno una qualifica principale (attestato regionale, OSS o UNI
                11766) verificata e non scaduta. Verificala nel riquadro Qualifiche.
              </p>
            )}
            <div className="flex flex-wrap gap-2">
              {actions[profile.status].map((action) => (
                <Button
                  type="button"
                  size="lg"
                  key={action.decision}
                  aria-pressed={decision === action.decision}
                  disabled={action.decision === "active" && notCertified}
                  aria-describedby={
                    action.decision === "active" && notCertified ? missingId : undefined
                  }
                  variant={
                    // Letting her work is the main action, until another one is picked.
                    (decision ?? "active") === action.decision ? "default" : "outline"
                  }
                  onClick={() => {
                    setDecision(action.decision);
                    review.reset();
                  }}
                >
                  {action.label}
                </Button>
              ))}
            </div>
            {decision && (
              <>
                {decision === "active" && (
                  <label className="block font-medium">
                    Livello CCNL (obbligatorio)
                    <select
                      className="mt-1 block h-10 w-full rounded-lg border border-input bg-card px-2"
                      required
                      value={level}
                      onChange={(e) => setLevel(e.target.value)}
                    >
                      <option value="">Seleziona il livello</option>
                      <option value="CS">CS</option>
                      <option value="DS">DS</option>
                    </select>
                  </label>
                )}
                <label className="block font-medium">
                  Nota (facoltativa, massimo 2000 caratteri)
                  <textarea
                    rows={4}
                    maxLength={2000}
                    value={note}
                    aria-invalid={invalidNote}
                    className="mt-1 block w-full rounded-lg border border-input p-2 font-normal"
                    onChange={(e) => setNote(e.target.value)}
                  />
                </label>
                {invalidNote && (
                  <p role="alert" className="text-destructive">
                    La nota contiene caratteri non validi o supera i 2000 caratteri.
                  </p>
                )}
                <Button
                  type="submit"
                  size="lg"
                  disabled={needsLevel || invalidNote || review.isPending}
                >
                  {review.isPending ? "Salvataggio…" : "Conferma decisione"}
                </Button>
              </>
            )}
          </fieldset>
          {review.error && (
            <p role="alert" className="text-destructive">
              {review.error.message}
            </p>
          )}
        </form>
      )}
    </section>
  );
}

export function Qualification({
  caregiverId,
  item,
  onVerified,
  onRefresh,
}: {
  caregiverId: string;
  item: Caregiver["qualifications"][number];
  onVerified: (item: Caregiver["qualifications"][number]) => void;
  onRefresh: (message: string) => void;
}) {
  const verify = useApiMutation(async () =>
    unwrap(
      await api.POST("/caregivers/{caregiver_id}/qualifications/{qualification_id}/verify", {
        params: { path: { caregiver_id: caregiverId, qualification_id: item.id } },
      }),
    ),
  );
  async function handleVerify() {
    try {
      onVerified(await verify.mutate(undefined));
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) onRefresh(conflictMessage);
    }
  }
  const verifiedAt = item.verified_at ?? verify.data?.verified_at;
  const name = item.title?.trim() || qualificationLabel[item.type];

  return (
    <li className="space-y-1 py-3 last:pb-0">
      <h3 className="font-bold">{qualificationLabel[item.type]}</h3>
      {item.title && <p>{item.title}</p>}
      <p>
        {item.issuer} · {formatDateIt(item.issued_on)}
      </p>
      {item.expires_on && <p>Scadenza: {formatDateIt(item.expires_on)}</p>}
      {item.document && (
        <p>
          <a
            href={`${API_BASE_URL}/caregivers/${caregiverId}/qualifications/${item.id}/document`}
            target="_blank"
            rel="noopener"
            className="font-bold text-brand underline underline-offset-4"
          >
            Apri il documento
            <span className="sr-only"> di {name}, in una nuova scheda</span>
          </a>{" "}
          <span className="text-muted-foreground">
            caricato il {formatDateIt(item.document.uploaded_at)}. Prima di verificare controlla
            l&apos;originale.
          </span>
        </p>
      )}
      {verifiedAt ? (
        <p role="status" className="font-bold text-brand">
          Verificata il {formatDateIt(verifiedAt)}
        </p>
      ) : (
        <Button size="lg" variant="outline" disabled={verify.isPending} onClick={handleVerify}>
          {verify.isPending ? "Verifica in corso…" : "Verifica"}
          <span className="sr-only"> {name}</span>
        </Button>
      )}
      {verify.error && (
        <p role="alert" className="text-destructive">
          {verify.error.message}
        </p>
      )}
    </li>
  );
}

"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Phone } from "lucide-react";
import { toast } from "sonner";

import { FamilyRequestWizard } from "@/components/family/family-request-wizard";
import { BackLink } from "@/components/staff/back-link";
import { Button } from "@/components/ui/button";
import { api, toApiError, unwrap, unwrapVoid, useApi } from "@/lib/api/client";

import { formatDateTimeIt } from "./labels";
import { formDraftFromCall } from "./phone-draft";

/** The operator calls back, reads the answers to the person and completes them. */
export function PhoneDraftPage({ draftId }: { draftId: string }) {
  const router = useRouter();
  const path = { draft_id: draftId };
  const { data, error, refetch } = useApi(
    async (signal) =>
      unwrap(
        await api.GET("/phone-drafts/{draft_id}", { params: { path }, signal, cache: "no-store" }),
      ),
    [draftId],
  );

  return (
    <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-6 px-4 py-8 sm:px-6">
      <BackLink href="/operatore">Torna alle richieste</BackLink>
      <h1 className="text-2xl font-bold sm:text-3xl">Telefonata da completare</h1>
      {error?.status === 404 ? (
        <p role="alert">Questa telefonata non c&apos;è più: è già stata completata o eliminata.</p>
      ) : error ? (
        <div className="flex flex-wrap items-center gap-3">
          <p role="alert" className="text-destructive">
            {error.message}
          </p>
          <Button variant="outline" size="lg" onClick={refetch}>
            Riprova
          </Button>
        </div>
      ) : !data ? (
        <p role="status">Caricamento delle risposte...</p>
      ) : (
        <>
          <div className="flex flex-col gap-3 text-base">
            <p className="flex flex-wrap items-center gap-x-3">
              <span>
                Richiama <strong>{data.first_name ?? "chi ha telefonato"}</strong>:
              </span>
              <a
                href={`tel:${data.phone}`}
                className="inline-flex min-h-11 items-center gap-2 text-lg font-bold text-brand underline underline-offset-4"
              >
                <Phone className="size-5" aria-hidden="true" />
                {data.phone}
              </a>
              <span className="text-muted-foreground">
                ha chiamato il {formatDateTimeIt(data.created_at)}
              </span>
            </p>
            <p>
              Le risposte già inserite le ha capite un assistente automatico: rileggile insieme alla
              persona, una per una. Il consenso sui dati di salute va chiesto di nuovo a voce.
            </p>
            <Discard draftId={draftId} onDone={() => router.replace("/operatore")} />
          </div>
          <FamilyRequestWizard
            assisted={{
              draft: formDraftFromCall(data),
              send: async (body) =>
                unwrap(
                  await api.POST("/phone-drafts/{draft_id}/request", { params: { path }, body }),
                ),
              onSent: (created) => {
                toast.success(created.message_it);
                router.replace(`/operatore/richieste/${created.id}`);
              },
            }}
          />
        </>
      )}
    </main>
  );
}

function Discard({ draftId, onDone }: { draftId: string; onDone: () => void }) {
  const [asking, setAsking] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");

  async function discard() {
    setPending(true);
    setError("");
    try {
      unwrapVoid(
        await api.DELETE("/phone-drafts/{draft_id}", { params: { path: { draft_id: draftId } } }),
      );
      toast.success("Risposte eliminate.");
      onDone();
    } catch (err: unknown) {
      const problem = toApiError(err);
      if (problem.status === 404) return onDone(); // a colleague was quicker
      setError(problem.message);
      setPending(false);
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-3">
      {asking ? (
        <div role="group" aria-label="Eliminare le risposte?" className="flex flex-wrap gap-3">
          <Button
            type="button"
            variant="destructive"
            size="lg"
            autoFocus
            disabled={pending}
            onClick={() => void discard()}
          >
            Sì, elimina le risposte
          </Button>
          <Button type="button" variant="outline" size="lg" onClick={() => setAsking(false)}>
            No, tieni
          </Button>
        </div>
      ) : (
        <Button type="button" variant="outline" size="lg" onClick={() => setAsking(true)}>
          Non serve più
        </Button>
      )}
      {error && (
        <p role="alert" className="text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}

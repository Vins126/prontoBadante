"use client";

import { useRef, useState } from "react";
import { Phone } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { api, toApiError, unwrap, unwrapVoid, useApi, type components } from "@/lib/api/client";

import { formatDateTimeIt, formatRequestAge } from "./labels";

type Callback = components["schemas"]["CallbackOut"];

/** People who left only a name and a phone. Nobody waiting: nothing is shown. */
export function CallbackList() {
  const { data, error, refetch } = useApi(
    async (signal) => unwrap(await api.GET("/callbacks", { signal, cache: "no-store" })),
    [],
  );
  const [doneIds, setDoneIds] = useState<string[]>([]);
  const [notice, setNotice] = useState("");
  const noticeRef = useRef<HTMLParagraphElement>(null);
  const waiting = data?.filter((item) => !doneIds.includes(item.id)) ?? [];

  if (error) {
    return (
      <div className="flex flex-wrap items-center gap-3">
        <p role="alert" className="text-base text-destructive">
          Elenco delle persone da richiamare: {error.message}
        </p>
        <Button variant="outline" size="lg" onClick={refetch}>
          Riprova
        </Button>
      </div>
    );
  }

  return (
    <>
      <p ref={noticeRef} role="status" tabIndex={-1} className="text-base font-bold empty:hidden">
        {notice}
      </p>
      {waiting.length > 0 && (
        <Card className="gap-0 border-2 border-amber-400 py-0 text-base">
          <div className="border-b bg-amber-50 px-4 py-3 text-amber-950">
            <h2 className="text-lg font-bold">Da richiamare ({waiting.length})</h2>
            <p>Hanno lasciato solo nome e telefono, senza compilare il modulo.</p>
          </div>
          <ul aria-label="Persone da richiamare" className="divide-y">
            {waiting.map((item) => (
              <CallbackRow
                key={item.id}
                item={item}
                onDone={() => {
                  setDoneIds((ids) => [...ids, item.id]);
                  setNotice(`Nome e telefono di ${item.first_name} cancellati.`);
                  noticeRef.current?.focus();
                }}
              />
            ))}
          </ul>
        </Card>
      )}
    </>
  );
}

function CallbackRow({ item, onDone }: { item: Callback; onDone: () => void }) {
  const [asking, setAsking] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  async function close() {
    setSaving(true);
    setError("");
    try {
      unwrapVoid(
        await api.DELETE("/callbacks/{callback_id}", {
          params: { path: { callback_id: item.id } },
        }),
      );
      onDone();
    } catch (err: unknown) {
      const problem = toApiError(err);
      // Already gone: a colleague called, or the person sent the whole form.
      if (problem.status === 404) onDone();
      else {
        setError(problem.message);
        setSaving(false);
      }
    }
  }

  return (
    <li className="flex flex-wrap items-center justify-between gap-3 p-4">
      <div className="flex flex-col gap-1">
        <p className="text-lg font-bold wrap-anywhere">{item.first_name}</p>
        <p className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <a
            href={`tel:${item.phone}`}
            className="inline-flex min-h-11 items-center gap-2 text-lg font-bold text-brand underline underline-offset-4"
          >
            <Phone className="size-5" aria-hidden="true" />
            {item.phone}
          </a>
          <time dateTime={item.created_at} title={formatDateTimeIt(item.created_at)}>
            {formatRequestAge(item.created_at)}
          </time>
        </p>
      </div>
      {asking ? (
        <div
          role="group"
          aria-label={`Cancellare ${item.first_name}?`}
          className="flex flex-wrap items-center gap-2"
        >
          <p className="w-full sm:w-auto">Cancelliamo nome e telefono?</p>
          <Button autoFocus size="lg" disabled={saving} onClick={() => void close()}>
            {saving ? "Cancellazione…" : "Sì, ho chiamato"}
          </Button>
          <Button variant="outline" size="lg" disabled={saving} onClick={() => setAsking(false)}>
            No, tieni
          </Button>
        </div>
      ) : (
        <Button
          variant="outline"
          size="lg"
          onClick={() => setAsking(true)}
          aria-label={`Ho chiamato ${item.first_name}`}
          className="h-11 text-base"
        >
          Ho chiamato
        </Button>
      )}
      {error && (
        <p role="alert" className="w-full text-destructive">
          {error}
        </p>
      )}
    </li>
  );
}

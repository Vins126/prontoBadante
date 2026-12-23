"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api, toApiError, unwrap, useApi } from "@/lib/api/client";

/** The emails about work, on or off for this account only. */
export function EmailNotices() {
  const { data, error, refetch } = useApi(
    async (signal) => unwrap(await api.GET("/auth/email-notices", { signal, cache: "no-store" })),
    [],
  );
  const [changed, setChanged] = useState<boolean | null>(null);
  const [pending, setPending] = useState(false);
  const [failed, setFailed] = useState("");
  const enabled = changed ?? data?.enabled;

  async function save(wanted: boolean) {
    setPending(true);
    setFailed("");
    try {
      const body = { enabled: wanted };
      setChanged(unwrap(await api.PUT("/auth/email-notices", { body })).enabled);
    } catch (err: unknown) {
      setFailed(toApiError(err).message);
    } finally {
      setPending(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <h2 className="text-lg font-semibold">Avvisi per email</h2>
        </CardTitle>
        <CardDescription className="text-sm">
          Un&apos;email quando arriva una richiesta, quando una badante risponde e quando una
          ricerca non riesce. Contiene solo il link alla richiesta.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {failed && (
          <p role="alert" className="text-destructive">
            {failed}
          </p>
        )}
        {error ? (
          <div role="alert" className="flex flex-wrap items-center gap-3">
            {error.message}
            <Button variant="outline" onClick={refetch}>
              Riprova
            </Button>
          </div>
        ) : enabled === undefined ? (
          <p>Caricamento…</p>
        ) : (
          <label className="flex w-fit cursor-pointer items-center gap-3 py-2 font-medium">
            <input
              type="checkbox"
              className="size-5 accent-brand"
              checked={enabled}
              disabled={pending}
              onChange={(event) => void save(event.target.checked)}
            />
            Mandami gli avvisi
          </label>
        )}
      </CardContent>
    </Card>
  );
}

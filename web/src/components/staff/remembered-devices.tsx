"use client";

import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api, toApiError, unwrap, unwrapVoid, useApi, type components } from "@/lib/api/client";

type Device = components["schemas"]["DeviceOut"];

const day = new Intl.DateTimeFormat("it-IT", { dateStyle: "long", timeZone: "Europe/Rome" });

/** The browsers where only the password is asked, for 30 days after the code. */
export function RememberedDevices() {
  const { data, error, refetch } = useApi(
    async (signal) => unwrap(await api.GET("/auth/devices", { signal, cache: "no-store" })),
    [],
  );
  const [gone, setGone] = useState<string[]>([]);
  const [pending, setPending] = useState(false);
  const [failed, setFailed] = useState("");
  const [notice, setNotice] = useState("");
  const devices = data?.filter((device) => !gone.includes(device.id)) ?? [];

  async function forget(list: Device[]) {
    setPending(true);
    setFailed("");
    setNotice("");
    try {
      unwrapVoid(
        list.length === 1
          ? await api.DELETE("/auth/devices/{device_id}", {
              params: { path: { device_id: list[0].id } },
            })
          : await api.DELETE("/auth/devices"),
      );
      setGone((ids) => [...ids, ...list.map((device) => device.id)]);
      setNotice("Fatto. Al prossimo accesso da lì servirà di nuovo il codice.");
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
          <h2 className="text-lg font-semibold">Computer ricordati</h2>
        </CardTitle>
        <CardDescription className="text-sm">
          Qui per 30 giorni basta la password, senza il codice. Se ne hai perso uno, dimenticalo e
          cambia la password: così si chiudono anche gli accessi aperti.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <p role="status" className="font-bold text-brand empty:hidden">
          {notice}
        </p>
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
        ) : !data ? (
          <p>Caricamento…</p>
        ) : devices.length === 0 ? (
          <p className="text-muted-foreground">
            Nessun computer ricordato: a ogni accesso serve il codice.
          </p>
        ) : (
          <>
            <ul aria-label="Computer ricordati" className="divide-y rounded-xl border">
              {devices.map((device) => (
                <li key={device.id} className="flex flex-wrap items-center gap-3 p-4">
                  <div className="mr-auto">
                    <p className="flex flex-wrap items-center gap-2 font-bold">
                      {device.label}
                      {device.current && <Badge variant="secondary">Questo computer</Badge>}
                    </p>
                    <p className="text-sm text-muted-foreground">
                      Dal {day.format(new Date(device.created_at))}, ultimo accesso il{" "}
                      {day.format(new Date(device.last_used_at))}. Scade il{" "}
                      {day.format(new Date(device.expires_at))}.
                    </p>
                  </div>
                  <Button
                    variant="outline"
                    className="h-10 px-4"
                    aria-label={`Dimentica ${device.label}, ricordato dal ${day.format(new Date(device.created_at))}`}
                    disabled={pending}
                    onClick={() => void forget([device])}
                  >
                    Dimentica
                  </Button>
                </li>
              ))}
            </ul>
            {devices.length > 1 && (
              <Button
                variant="outline"
                className="h-10 px-4"
                disabled={pending}
                onClick={() => void forget(devices)}
              >
                Dimentica tutti
              </Button>
            )}
          </>
        )}
      </CardContent>
    </Card>
  );
}

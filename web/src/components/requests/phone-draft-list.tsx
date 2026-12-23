"use client";

import Link from "next/link";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { api, unwrap, useApi } from "@/lib/api/client";

import { formatDateTimeIt, formatRequestAge } from "./labels";

/** Calls answered by the voice assistant. None: nothing is shown. */
export function PhoneDraftList() {
  const { data, error, refetch } = useApi(
    async (signal) => unwrap(await api.GET("/phone-drafts", { signal, cache: "no-store" })),
    [],
  );

  if (error) {
    return (
      <div className="flex flex-wrap items-center gap-3">
        <p role="alert" className="text-base text-destructive">
          Elenco delle telefonate da completare: {error.message}
        </p>
        <Button variant="outline" size="lg" onClick={refetch}>
          Riprova
        </Button>
      </div>
    );
  }
  if (!data?.length) return null;

  return (
    <Card className="gap-0 border-2 border-amber-400 py-0 text-base">
      <div className="border-b bg-amber-50 px-4 py-3 text-amber-950">
        <h2 className="text-lg font-bold">Telefonate da completare ({data.length})</h2>
        <p>
          Hanno risposto all&apos;assistente automatico. Richiamali e controlla le risposte insieme
          a loro: solo dopo diventano una richiesta.
        </p>
      </div>
      <ul aria-label="Telefonate da completare" className="divide-y">
        {data.map((item) => (
          <li key={item.id} className="flex flex-wrap items-center justify-between gap-3 p-4">
            <div className="flex flex-col gap-1">
              <p className="text-lg font-bold wrap-anywhere">
                {item.first_name ?? "Nome non indicato"}
              </p>
              <p>
                {item.phone} ·{" "}
                <time dateTime={item.created_at} title={formatDateTimeIt(item.created_at)}>
                  {formatRequestAge(item.created_at)}
                </time>
              </p>
            </div>
            <Button asChild size="lg">
              <Link href={`/operatore/telefonate/${item.id}`}>
                Controlla le risposte
                <span className="sr-only"> di {item.first_name ?? item.phone}</span>
              </Link>
            </Button>
          </li>
        ))}
      </ul>
    </Card>
  );
}

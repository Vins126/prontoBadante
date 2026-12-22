"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Table,
  TableHeader,
  TableHead,
  TableBody,
  TableCell,
  TableRow,
} from "@/components/ui/table";
import { api, unwrap, useApi, type components } from "@/lib/api/client";
import { dateTime, LoadState, usd } from "./common";

const purpose: Record<components["schemas"]["LlmPurpose"], string> = {
  extract: "Estrazione",
  judge: "Valutazione",
  explain: "Spiegazione",
  eval_judge: "Verifica del modello",
};
const size = 20;

export function LlmCalls() {
  const [page, setPage] = useState(1);
  const { data, error, refetch, isValidating } = useApi(
    async (signal) =>
      unwrap(await api.GET("/admin/llm-calls", { signal, params: { query: { page, size } } })),
    [page],
  );
  if (error || !data || isValidating) return <LoadState error={error} refetch={refetch} />;
  if (!data.total) return <p className="text-muted-foreground">Nessuna chiamata registrata.</p>;
  return (
    <div className="space-y-4">
      <div className="rounded-xl border">
        <Table aria-label="Chiamate all'AI">
          <TableHeader className="bg-muted">
            <TableRow>
              {[
                "Data e ora",
                "Scopo",
                "Modello",
                "Versione prompt",
                "Token in / out",
                "Costo",
                "Latenza",
                "Esito",
              ].map((label) => (
                <TableHead scope="col" key={label}>
                  {label}
                </TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {data.items.map((call) => (
              <TableRow key={call.id}>
                <TableCell>{dateTime.format(new Date(call.created_at))}</TableCell>
                <TableCell>{purpose[call.purpose]}</TableCell>
                <TableCell className="max-w-56 whitespace-normal wrap-anywhere">
                  {call.model}
                </TableCell>
                <TableCell>{call.prompt_version}</TableCell>
                <TableCell>
                  {call.input_tokens ?? "—"} / {call.output_tokens ?? "—"}
                </TableCell>
                <TableCell>
                  {call.cost_usd === null ? "—" : usd.format(Number(call.cost_usd))}
                </TableCell>
                <TableCell>{call.latency_ms === null ? "—" : call.latency_ms + " ms"}</TableCell>
                <TableCell className={call.success ? "text-brand" : "text-destructive"}>
                  {call.success ? "Riuscita" : "Errore"}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <div className="flex flex-wrap items-center justify-end gap-3 text-sm">
        <span className="mr-auto" role="status">
          Pagina {page} di {Math.ceil(data.total / size)} · {data.total} chiamate
        </span>
        <Button variant="outline" disabled={page === 1} onClick={() => setPage(page - 1)}>
          Precedente
        </Button>
        <Button
          variant="outline"
          disabled={page * size >= data.total}
          onClick={() => setPage(page + 1)}
        >
          Successiva
        </Button>
      </div>
    </div>
  );
}

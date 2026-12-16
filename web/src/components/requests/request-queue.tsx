"use client";

import Link from "next/link";
import { useState } from "react";
import { ChevronLeft, ChevronRight, Phone, RefreshCw } from "lucide-react";

import { useStaffUser } from "@/components/staff/staff-shell";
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
import {
  Table,
  TableBody,
  TableCaption,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { api, unwrap, useApi, type components } from "@/lib/api/client";
import { requestStatusLabel } from "@/lib/labels";
import { cn } from "@/lib/utils";

import {
  REQUEST_STATUSES,
  availabilityTypeLabel,
  formatDateTimeIt,
  formatRequestAge,
  shortRequestCode,
  statusBadgeClassName,
  type CareRequestSummary,
  type RequestStatus,
} from "./labels";

type CareRequestPage = components["schemas"]["Page_CareRequestSummary_"];

const DEFAULT_PAGE_SIZE = 25;

/**
 * Checks whether a summary item carries `prefers_phone_call=true`.
 * The frozen MVP OpenAPI `CareRequestSummary` schema does not include this field yet;
 * when a future contract adds it, the "Chiamare" badge renders automatically in the queue.
 */
function prefersPhoneCall(item: CareRequestSummary): boolean {
  return (
    "prefers_phone_call" in item &&
    (item as CareRequestSummary & { prefers_phone_call?: unknown }).prefers_phone_call === true
  );
}

export interface RequestQueueProps {
  pageSize?: number;
}

export function RequestQueue({ pageSize = DEFAULT_PAGE_SIZE }: RequestQueueProps) {
  const currentUser = useStaffUser();
  const [selectedStatus, setSelectedStatus] = useState<RequestStatus | "all">("all");
  const [page, setPage] = useState(1);

  const { data, error, isLoading, isValidating, refetch } = useApi<CareRequestPage>(
    async (signal) =>
      unwrap(
        await api.GET("/requests", {
          params: {
            query: {
              status: selectedStatus === "all" ? undefined : selectedStatus,
              page,
              size: pageSize,
            },
          },
          signal,
        }),
      ),
    [selectedStatus, page, pageSize],
  );

  const items = data?.items ?? [];
  const total = data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const rangeStart = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const rangeEnd = total === 0 ? 0 : Math.min(page * pageSize, total);

  function handleSelectStatus(next: RequestStatus | "all") {
    setSelectedStatus(next);
    setPage(1);
  }

  return (
    <main className="mx-auto w-full max-w-6xl px-6 py-8">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-foreground">
            Richieste da gestire
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Le richieste ricevute in attesa di contatto appaiono per prime, dalla più vecchia alla
            più recente.
          </p>
        </div>

        <Button
          type="button"
          variant="outline"
          size="lg"
          onClick={refetch}
          disabled={isValidating}
          className="h-9 gap-2"
        >
          <RefreshCw className={cn("size-4", isValidating && "animate-spin")} aria-hidden="true" />
          <span>{isValidating ? "Aggiornamento..." : "Aggiorna"}</span>
        </Button>
      </div>

      <section aria-label="Filtri per stato" className="mt-6">
        <div role="group" aria-label="Filtra richieste per stato" className="flex flex-wrap gap-2">
          <Button
            type="button"
            variant={selectedStatus === "all" ? "default" : "outline"}
            size="lg"
            aria-pressed={selectedStatus === "all"}
            onClick={() => handleSelectStatus("all")}
            className="h-9"
          >
            Tutte
          </Button>
          {REQUEST_STATUSES.map((status) => {
            const active = selectedStatus === status;
            return (
              <Button
                key={status}
                type="button"
                variant={active ? "default" : "outline"}
                size="lg"
                aria-pressed={active}
                onClick={() => handleSelectStatus(status)}
                className="h-9"
              >
                {requestStatusLabel[status]}
              </Button>
            );
          })}
        </div>
      </section>

      <div className="mt-6">
        {isLoading ? (
          <Card>
            <CardContent className="py-12 text-center text-base text-muted-foreground">
              Caricamento richieste in corso...
            </CardContent>
          </Card>
        ) : error ? (
          <Card>
            <CardHeader>
              <CardTitle>
                <h2 className="text-lg font-semibold">Impossibile caricare le richieste</h2>
              </CardTitle>
              <CardDescription role="alert" className="text-base text-destructive">
                {error.message}
              </CardDescription>
            </CardHeader>
            <CardFooter>
              <Button type="button" onClick={refetch} size="lg" className="h-9">
                Riprova
              </Button>
            </CardFooter>
          </Card>
        ) : items.length === 0 ? (
          <Card>
            <CardHeader>
              <CardTitle>
                <h2 className="text-lg font-semibold">Nessuna richiesta trovata</h2>
              </CardTitle>
              <CardDescription className="text-base">
                {selectedStatus === "all"
                  ? "Al momento non ci sono richieste di assistenza in coda."
                  : `Non ci sono richieste nello stato "${requestStatusLabel[selectedStatus]}".`}
              </CardDescription>
            </CardHeader>
            {selectedStatus !== "all" ? (
              <CardFooter>
                <Button
                  type="button"
                  variant="outline"
                  size="lg"
                  className="h-9"
                  onClick={() => handleSelectStatus("all")}
                >
                  Mostra tutte le richieste
                </Button>
              </CardFooter>
            ) : null}
          </Card>
        ) : (
          <Card className="py-0">
            <div
              tabIndex={0}
              role="region"
              aria-labelledby="requests-queue-caption"
              className="overflow-x-auto"
            >
              <Table>
                <TableCaption id="requests-queue-caption" className="sr-only">
                  Elenco delle richieste di assistenza
                </TableCaption>
                <TableHeader className="bg-muted/40">
                  <TableRow>
                    <TableHead scope="col" className="px-4 py-3">
                      Richiesta
                    </TableHead>
                    <TableHead scope="col" className="px-4 py-3">
                      Stato
                    </TableHead>
                    <TableHead scope="col" className="px-4 py-3">
                      Assistenza
                    </TableHead>
                    <TableHead scope="col" className="px-4 py-3">
                      Comune (ISTAT)
                    </TableHead>
                    <TableHead scope="col" className="px-4 py-3">
                      In coda da
                    </TableHead>
                    <TableHead scope="col" className="px-4 py-3">
                      Assegnazione
                    </TableHead>
                    <TableHead scope="col" className="px-4 py-3 text-right">
                      Dettaglio
                    </TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {items.map((item) => {
                    const code = shortRequestCode(item.id);
                    const callPreferred = prefersPhoneCall(item);
                    const assignedToMe =
                      currentUser !== null && item.assigned_operator_id === currentUser.id;
                    const assignmentText = assignedToMe
                      ? "Assegnata a te"
                      : item.assigned_operator_id
                        ? "Assegnata"
                        : "Da assegnare";

                    return (
                      <TableRow key={item.id}>
                        <th
                          scope="row"
                          className="p-4 text-left align-middle font-mono text-sm font-medium whitespace-nowrap text-foreground"
                        >
                          <div className="flex flex-wrap items-center gap-2">
                            <span>#{code}</span>
                            {callPreferred ? (
                              <Badge
                                variant="outline"
                                className="border-amber-400 bg-amber-50 font-sans text-amber-950"
                              >
                                <Phone className="size-3" aria-hidden="true" />
                                <span>Chiamare</span>
                              </Badge>
                            ) : null}
                          </div>
                        </th>
                        <TableCell className="px-4 py-3">
                          <Badge
                            variant="outline"
                            className={cn("h-6 px-2.5", statusBadgeClassName(item.status))}
                          >
                            {requestStatusLabel[item.status]}
                          </Badge>
                        </TableCell>
                        <TableCell className="px-4 py-3">
                          {availabilityTypeLabel[item.care_type]}
                        </TableCell>
                        <TableCell className="px-4 py-3 font-mono">
                          {item.municipality_code}
                        </TableCell>
                        <TableCell className="px-4 py-3">
                          <time
                            dateTime={item.created_at}
                            title={formatDateTimeIt(item.created_at)}
                          >
                            {formatRequestAge(item.created_at)}
                          </time>
                        </TableCell>
                        <TableCell className="px-4 py-3 text-muted-foreground">
                          {assignmentText}
                        </TableCell>
                        <TableCell className="px-4 py-3 text-right">
                          <Button variant="outline" size="sm" asChild className="h-8">
                            <Link href={`/operatore/richieste/${item.id}`}>
                              Apri <span className="sr-only">richiesta #{code}</span>
                            </Link>
                          </Button>
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-4 border-t border-border px-4 py-3 text-sm">
              <p className="text-muted-foreground" aria-live="polite">
                Mostrate {rangeStart}–{rangeEnd} di {total}{" "}
                {total === 1 ? "richiesta" : "richieste"}
              </p>

              <nav aria-label="Paginazione richieste" className="flex items-center gap-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  className="h-9 gap-1"
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  disabled={page <= 1 || isValidating}
                >
                  <ChevronLeft className="size-4" aria-hidden="true" />
                  <span>Precedente</span>
                </Button>
                <span className="px-2 text-muted-foreground">
                  Pagina {page} di {totalPages}
                </span>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  className="h-9 gap-1"
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  disabled={page >= totalPages || isValidating}
                >
                  <span>Successiva</span>
                  <ChevronRight className="size-4" aria-hidden="true" />
                </Button>
              </nav>
            </div>
          </Card>
        )}
      </div>
    </main>
  );
}

"use client";

import Link from "next/link";
import { useState } from "react";
import { ChevronLeft, ChevronRight, RefreshCw, Search } from "lucide-react";

import { formatDateIt, municipalityLabel } from "@/components/requests/labels";
import { useStaffDraft } from "@/components/staff/use-staff-draft";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api, unwrap, useApi } from "@/lib/api/client";

import { statusLabel, type Status } from "./labels";

const pageSize = 25;
const filters = Object.keys(statusLabel) as Status[];
const isStatus = (value: unknown): value is Status | null =>
  value === null || filters.some((status) => status === value);

export function CaregiverList() {
  // Next's Activity restores this state on return from a profile. Only the filter also survives a
  // reload: the searched name stays out of the URL and of the storage.
  const [savedStatus, setStatus] = useStaffDraft<Status | null>(
    "caregivers:status",
    null,
    isStatus,
  );
  const status = savedStatus ?? undefined;
  const [page, setPage] = useState(1);
  const [draft, setDraft] = useState("");
  const [q, setQuery] = useState("");
  const [invalid, setInvalid] = useState(false);
  const { data, error, isValidating, refetch } = useApi(
    async (signal) =>
      unwrap(
        await api.GET("/caregivers", {
          params: { query: { status, q: q || undefined, page, size: pageSize } },
          signal,
          cache: "no-store",
        }),
      ),
    [status, q, page],
  );
  const pages = Math.max(1, Math.ceil((data?.total ?? 0) / pageSize));

  return (
    <main className="mx-auto w-full max-w-6xl space-y-5 px-4 py-8 sm:px-6">
      <div className="flex items-center justify-between gap-3">
        <h1 className="text-2xl font-bold tracking-tight">Badanti</h1>
        <Button size="lg" variant="outline" onClick={refetch} disabled={isValidating}>
          <RefreshCw aria-hidden="true" /> Aggiorna
        </Button>
      </div>
      <form
        role="search"
        className="flex max-w-lg flex-wrap items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          // B2 uses a GET query. Never send phone numbers, emails or control characters.
          if (draft.length > 80 || /[^\p{L}\p{M} '’\-]/u.test(draft)) {
            setInvalid(true);
            return;
          }
          setQuery(draft.trim());
          setPage(1);
        }}
      >
        <label className="min-w-0 flex-1 text-sm font-medium">
          Nome o cognome
          <Input
            type="search"
            className="mt-1 h-10"
            autoComplete="off"
            maxLength={80}
            value={draft}
            aria-invalid={invalid}
            onChange={(e) => {
              setDraft(e.target.value);
              setInvalid(false);
            }}
          />
        </label>
        <Button type="submit" size="lg" className="h-10">
          <Search aria-hidden="true" /> Cerca
        </Button>
        {invalid && (
          <p role="alert" className="w-full text-sm text-destructive">
            Inserisci solo un nome o un cognome, fino a 80 caratteri.
          </p>
        )}
      </form>
      <div role="group" aria-label="Filtra per stato" className="flex flex-wrap gap-2">
        {[undefined, ...filters].map((filter) => (
          <Button
            key={filter ?? "all"}
            size="lg"
            variant={status === filter ? "default" : "outline"}
            aria-pressed={status === filter}
            onClick={() => {
              setStatus(filter);
              setPage(1);
            }}
          >
            {filter ? statusLabel[filter] : "Tutte"}
          </Button>
        ))}
      </div>

      <Card className="gap-0 py-0">
        {isValidating ? (
          <p role="status" className="p-6">
            Caricamento badanti…
          </p>
        ) : error ? (
          <div className="space-y-3 p-6">
            <p role="alert" className="text-destructive">
              {error.message}
            </p>
            <Button onClick={refetch}>Riprova</Button>
          </div>
        ) : (
          data && (
            <>
              {data.items.length ? (
                <ul aria-label="Elenco badanti" className="divide-y">
                  <li
                    aria-hidden="true"
                    className="hidden grid-cols-[2fr_1fr_1fr_1.5fr_auto] gap-3 bg-muted/40 px-4 py-3 font-medium md:grid"
                  >
                    <span>Nome e cognome</span>
                    <span>Stato</span>
                    <span>Comune</span>
                    <span>Candidatura</span>
                    <span className="w-4" />
                  </li>
                  {data.items.map((item) => (
                    <li key={item.id}>
                      <Link
                        href={`/operatore/badanti/${item.id}`}
                        className="grid grid-cols-[1fr_auto] items-center gap-x-3 gap-y-1 p-4 hover:bg-muted/50 focus-visible:-outline-offset-4 md:grid-cols-[2fr_1fr_1fr_1.5fr_auto]"
                      >
                        <span className="font-bold text-brand underline underline-offset-4 wrap-anywhere">
                          {item.first_name} {item.last_name}
                          {item.skills_changed_at && (
                            <Badge variant="outline" className="ml-2 no-underline">
                              Competenze da ricontrollare
                            </Badge>
                          )}
                        </span>
                        <Badge variant={item.status === "active" ? "default" : "secondary"}>
                          {statusLabel[item.status]}
                        </Badge>
                        <span className="text-muted-foreground wrap-anywhere">
                          {municipalityLabel(item.municipality_name)}
                        </span>
                        <time className="text-muted-foreground" dateTime={item.created_at}>
                          <span className="sr-only">Candidatura del </span>
                          {formatDateIt(item.created_at)}
                        </time>
                        <ChevronRight className="hidden size-4 md:block" aria-hidden="true" />
                      </Link>
                    </li>
                  ))}
                </ul>
              ) : (
                <p role="status" className="p-6">
                  {page > pages
                    ? "Non ci sono più profili in questa pagina."
                    : "Nessuna badante trovata."}
                </p>
              )}
              <nav
                aria-label="Paginazione badanti"
                className="flex flex-wrap items-center justify-between gap-2 border-t p-4"
              >
                <p aria-live="polite" className="w-full text-muted-foreground sm:w-auto">
                  {data.total} {data.total === 1 ? "profilo" : "profili"}
                  {page <= pages && ` · Pagina ${page} di ${pages}`}
                </p>
                <div className="flex flex-wrap gap-2">
                  <Button
                    variant="outline"
                    size="lg"
                    disabled={page === 1}
                    onClick={() => setPage(Math.min(page - 1, pages))}
                  >
                    <ChevronLeft aria-hidden="true" /> Precedente
                  </Button>
                  <Button
                    variant="outline"
                    size="lg"
                    disabled={page >= pages}
                    onClick={() => setPage(page + 1)}
                  >
                    Successiva <ChevronRight aria-hidden="true" />
                  </Button>
                </div>
              </nav>
            </>
          )
        )}
      </Card>
    </main>
  );
}

"use client";

import Link from "next/link";
import { useState, type FormEvent, type ReactNode } from "react";
import { ChevronLeft, ChevronRight, Phone, RefreshCw, Search, X } from "lucide-react";

import { isPositiveInteger } from "@/components/staff/drafts";
import { useStaffUser } from "@/components/staff/staff-shell";
import { useStaffDraft } from "@/components/staff/use-staff-draft";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api, unwrap, useApi } from "@/lib/api/client";
import { requestStatusLabel } from "@/lib/labels";
import { cn } from "@/lib/utils";

import {
  REQUEST_GROUPS,
  availabilityTypeLabel,
  formatDateIt,
  formatDateTimeIt,
  formatRequestAge,
  municipalityLabel,
  nextActionLabel,
  requestGroupLabel,
  statusBadgeClassName,
  type CareRequestSummary,
  type RequestGroup,
} from "./labels";

const DEFAULT_PAGE_SIZE = 25;
const ROW_COLUMNS = "md:grid-cols-[minmax(0,2fr)_minmax(0,1.6fr)_minmax(0,1fr)_13rem]";

/** "all" is where a search lands: the person looked for can be in any group. */
type Selection = RequestGroup | "all";

const isSelection = (value: unknown): value is Selection =>
  value === "all" || REQUEST_GROUPS.some((group) => group === value);

const isBoolean = (value: unknown): value is boolean => typeof value === "boolean";

export interface RequestQueueProps {
  pageSize?: number;
  /** Shown between the title and the groups. */
  children?: ReactNode;
}

export function RequestQueue({ pageSize = DEFAULT_PAGE_SIZE, children }: RequestQueueProps) {
  const [savedGroup, setGroup] = useStaffDraft<Selection>("queue:group", "to_call", isSelection);
  const [mine, setMine] = useStaffDraft("queue:mine", false, isBoolean);
  const [page, setPage] = useStaffDraft("queue:page", 1, isPositiveInteger);
  // The searched name stays out of the page address and of the browser storage.
  const [text, setText] = useState("");
  const [q, setQuery] = useState("");
  const [invalid, setInvalid] = useState(false);
  // After a reload the search is gone, and with it the list of its results.
  const group = savedGroup === "all" && !q ? "to_call" : savedGroup;

  const { data, error, isValidating, refetch } = useApi(
    async (signal) =>
      unwrap(
        await api.GET("/requests", {
          params: {
            query: {
              group: group === "all" ? undefined : group,
              q: q || undefined,
              mine: mine || undefined,
              page,
              size: pageSize,
            },
          },
          signal,
          cache: "no-store",
        }),
      ),
    [group, q, mine, page, pageSize],
  );
  const total = data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / pageSize));

  function open(next: Selection) {
    setGroup(next);
    setPage(1);
  }

  function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    // Sent in a GET query: never phone numbers, emails or control characters.
    if (/[^\p{L}\p{M} '’\-]/u.test(text)) {
      setInvalid(true);
      return;
    }
    const next = text.trim();
    setQuery(next);
    open(next ? "all" : "to_call");
  }

  function clearSearch() {
    setText("");
    setQuery("");
    setInvalid(false);
    open("to_call");
  }

  return (
    <main className="mx-auto flex w-full max-w-6xl flex-col gap-5 px-4 py-8 sm:px-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <h1 className="text-2xl font-bold tracking-tight">Richieste da gestire</h1>
        <form
          role="search"
          onSubmit={handleSearch}
          className="flex w-full flex-wrap items-end gap-2 sm:w-auto"
        >
          <label className="min-w-0 flex-1 text-base font-medium sm:w-72 sm:flex-none">
            Cerca per nome o comune
            <Input
              type="search"
              className="mt-1 h-11"
              autoComplete="off"
              maxLength={80}
              value={text}
              aria-invalid={invalid}
              aria-describedby={invalid ? "queue-search-error" : undefined}
              onChange={(event) => {
                setText(event.target.value);
                setInvalid(false);
              }}
            />
          </label>
          <Button type="submit" className="h-11 px-4 text-base">
            <Search aria-hidden="true" /> Cerca
          </Button>
          {invalid && (
            <p id="queue-search-error" role="alert" className="w-full text-base text-destructive">
              Scrivi solo un nome o un comune, senza numeri.
            </p>
          )}
        </form>
      </div>

      {children}

      <label className="flex w-fit cursor-pointer items-center gap-3 py-1 text-base font-medium">
        <input
          type="checkbox"
          className="size-5 accent-brand"
          checked={mine}
          onChange={(event) => {
            setMine(event.target.checked);
            setPage(1);
          }}
        />
        Solo le mie
      </label>

      <div
        role="group"
        aria-label="Richieste per prossima azione"
        className="grid grid-cols-2 gap-2 sm:grid-cols-3 sm:gap-3 lg:grid-cols-5"
      >
        {REQUEST_GROUPS.map((item) => {
          const active = group === item;
          return (
            <button
              key={item}
              type="button"
              aria-pressed={active}
              onClick={() => open(item)}
              className={cn(
                "flex cursor-pointer flex-col items-start gap-1 last:col-span-2 sm:last:col-span-1 rounded-xl border-2 px-4 py-3 text-left outline-none focus-visible:ring-3 focus-visible:ring-ring",
                active
                  ? "border-brand bg-brand text-white"
                  : "border-border bg-card hover:border-brand",
              )}
            >
              <span className="text-3xl leading-none font-extrabold">
                {data ? data.counts[item] : "–"}
              </span>{" "}
              <span className="text-base leading-tight font-semibold">
                {requestGroupLabel[item]}
              </span>
            </button>
          );
        })}
      </div>

      <Card className="gap-0 py-0 text-base">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-3">
          <h2 className="text-lg font-bold wrap-anywhere">
            {group === "all" ? "Risultati" : requestGroupLabel[group]}
            {q && ` per «${q}»`}
          </h2>
          <div className="flex flex-wrap gap-2">
            {q && (
              <Button variant="outline" onClick={clearSearch} className="h-10 text-base">
                <X aria-hidden="true" /> Togli la ricerca
              </Button>
            )}
            <Button
              variant="outline"
              onClick={refetch}
              disabled={isValidating}
              className="h-10 text-base"
            >
              <RefreshCw className={cn(isValidating && "animate-spin")} aria-hidden="true" />
              Aggiorna
            </Button>
          </div>
        </div>

        {isValidating ? (
          <p role="status" className="p-6">
            Caricamento richieste…
          </p>
        ) : error ? (
          <div className="flex flex-col items-start gap-3 p-6">
            <p role="alert" className="text-destructive">
              {error.message}
            </p>
            <Button onClick={refetch} className="h-10 text-base">
              Riprova
            </Button>
          </div>
        ) : data?.items.length ? (
          <ul aria-label="Elenco delle richieste, dalla più vecchia" className="divide-y">
            <li
              aria-hidden="true"
              className={cn("hidden gap-4 bg-muted/40 px-4 py-3 font-medium md:grid", ROW_COLUMNS)}
            >
              <span>Famiglia</span>
              <span>Cosa serve</span>
              <span>Arrivata</span>
              <span>Prossima azione</span>
            </li>
            {data.items.map((item) => (
              <QueueRow
                key={item.id}
                item={item}
                // Inside a group with one status, the group name already says it.
                showStatus={group === "all" || group === "to_match" || group === "closed"}
              />
            ))}
          </ul>
        ) : (
          <p role="status" className="p-6">
            {total > 0
              ? "Non ci sono più richieste in questa pagina."
              : q
                ? "Nessuna richiesta trovata. Controlla i numeri qui sopra: potrebbe essere in un altro gruppo."
                : mine
                  ? "Nessuna richiesta affidata a te in questo gruppo."
                  : "Nessuna richiesta in questo gruppo."}
          </p>
        )}

        {!isValidating && data && total > 0 && (
          <nav
            aria-label="Paginazione richieste"
            className="flex flex-wrap items-center justify-between gap-2 border-t p-4"
          >
            <p aria-live="polite" className="w-full text-muted-foreground sm:w-auto">
              {total} {total === 1 ? "richiesta" : "richieste"}
              {page <= pages && ` · Pagina ${page} di ${pages}`}
            </p>
            <div className="flex flex-wrap gap-2">
              <Button
                variant="outline"
                className="h-10 text-base"
                disabled={page === 1}
                onClick={() => setPage(Math.min(page - 1, pages))}
              >
                <ChevronLeft aria-hidden="true" /> Precedente
              </Button>
              <Button
                variant="outline"
                className="h-10 text-base"
                disabled={page >= pages}
                onClick={() => setPage(page + 1)}
              >
                Successiva <ChevronRight aria-hidden="true" />
              </Button>
            </div>
          </nav>
        )}
      </Card>
    </main>
  );
}

function QueueRow({ item, showStatus }: { item: CareRequestSummary; showStatus: boolean }) {
  const currentUser = useStaffUser();
  const over = ["placed", "closed", "cancelled"].includes(item.status);
  const wantsCall = item.prefers_phone_call && !over;
  const urgent = item.family_accepted || (wantsCall && item.status === "submitted");
  return (
    <li className={cn("grid gap-x-4 gap-y-2 p-4 md:items-center", ROW_COLUMNS)}>
      <div className="flex flex-col items-start gap-1">
        <p className="text-lg leading-snug font-bold wrap-anywhere">{item.requester_name}</p>
        <p className="text-muted-foreground wrap-anywhere">per {item.care_recipient_first_name}</p>
        {wantsCall && (
          <Badge
            variant="outline"
            className="h-7 border-amber-400 bg-amber-50 px-2.5 text-base text-amber-950"
          >
            <Phone aria-hidden="true" /> Vuole una telefonata
          </Badge>
        )}
        {item.family_accepted && (
          <Badge className="h-7 px-2.5 text-base">La famiglia ha accettato</Badge>
        )}
        {showStatus && (
          <Badge
            variant="outline"
            className={cn("h-7 px-2.5 text-base", statusBadgeClassName(item.status))}
          >
            {requestStatusLabel[item.status]}
          </Badge>
        )}
      </div>
      <div className="wrap-anywhere">
        <p>
          {availabilityTypeLabel[item.care_type]}, {municipalityLabel(item.municipality_name)}
        </p>
        <p className="text-muted-foreground">dal {formatDateIt(item.start_date)}</p>
      </div>
      <div>
        <time
          dateTime={item.created_at}
          title={formatDateTimeIt(item.created_at)}
          className="font-semibold"
        >
          <span className="font-normal md:sr-only">Arrivata </span>
          {formatRequestAge(item.created_at)}
        </time>
        {item.assigned_operator_id && (
          <p className="text-muted-foreground">
            {item.assigned_operator_id === currentUser?.id
              ? "Assegnata a te"
              : "Assegnata a un collega"}
          </p>
        )}
      </div>
      <Button
        asChild
        variant={urgent ? "default" : "outline"}
        className={cn("h-11 text-base font-bold", !urgent && "border-2 border-brand text-brand")}
      >
        <Link href={`/operatore/richieste/${item.id}`}>
          {item.family_accepted ? "Conferma la risposta" : nextActionLabel[item.status]}
          <span className="sr-only">: {item.requester_name}</span>
        </Link>
      </Button>
    </li>
  );
}

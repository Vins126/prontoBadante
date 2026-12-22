"use client";

import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { api, unwrap, useApi } from "@/lib/api/client";

import { AUDIT_ACTIONS, actorLabel, entityHref } from "./audit-labels";
import { dateTime, LoadState } from "./common";

const SIZE = 50;
const EMPTY = { actor: "", action: "", from: "", to: "" };
const SELECT =
  "h-10 rounded-lg border border-input bg-background px-2.5 text-sm focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none";
const LINK = "font-bold text-brand underline underline-offset-4";

/** `about`: only the rows on one request or caregiver. */
export function AuditTrail({ about }: { about: string | null }) {
  const [filters, setFilters] = useState(EMPTY);
  const [page, setPage] = useState(1);
  const { data: users } = useApi(
    async (signal) => unwrap(await api.GET("/admin/users", { signal })),
    [],
  );
  const { data, error, refetch, isValidating } = useApi(
    async (signal) =>
      unwrap(
        await api.GET("/admin/audit", {
          signal,
          params: {
            query: {
              page,
              size: SIZE,
              entity_id: about ?? undefined,
              actor_id: filters.actor || undefined,
              action: filters.action || undefined,
              from_day: filters.from || undefined,
              to_day: filters.to || undefined,
            },
          },
        }),
      ),
    [page, about, filters],
  );
  const change = (patch: Partial<typeof EMPTY>) => {
    setFilters((current) => ({ ...current, ...patch }));
    setPage(1);
  };
  const filtered = Object.values(filters).some(Boolean);

  return (
    <div className="space-y-5">
      {about && (
        <p>
          Solo le righe su una persona.{" "}
          <Link href="/admin/accessi" className={LINK}>
            Mostra tutto il registro
          </Link>
        </p>
      )}
      <div role="group" aria-label="Filtri" className="flex flex-wrap items-end gap-4">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="audit-actor">Persona</Label>
          <select
            id="audit-actor"
            value={filters.actor}
            onChange={(e) => change({ actor: e.target.value })}
            className={SELECT}
          >
            <option value="">Tutte</option>
            {users?.map((user) => (
              <option key={user.id} value={user.id}>
                {user.full_name}
              </option>
            ))}
          </select>
        </div>
        <div className="flex min-w-0 flex-col gap-1.5">
          <Label htmlFor="audit-action">Azione</Label>
          <select
            id="audit-action"
            value={filters.action}
            onChange={(e) => change({ action: e.target.value })}
            className={`${SELECT} max-w-full`}
          >
            <option value="">Tutte</option>
            {Object.entries(AUDIT_ACTIONS)
              .sort(([, a], [, b]) => a.localeCompare(b, "it"))
              .map(([action, label]) => (
                <option key={action} value={action}>
                  {label}
                </option>
              ))}
          </select>
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="audit-from">Dal</Label>
          <Input
            id="audit-from"
            type="date"
            value={filters.from}
            max={filters.to || undefined}
            onChange={(e) => change({ from: e.target.value })}
            className="h-10"
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="audit-to">Al</Label>
          <Input
            id="audit-to"
            type="date"
            value={filters.to}
            min={filters.from || undefined}
            onChange={(e) => change({ to: e.target.value })}
            className="h-10"
          />
        </div>
        {filtered && (
          <Button variant="outline" className="h-10 px-4" onClick={() => change(EMPTY)}>
            Togli i filtri
          </Button>
        )}
      </div>

      {error || !data || isValidating ? (
        <LoadState error={error} refetch={refetch} />
      ) : data.total === 0 ? (
        <p role="status" className="text-muted-foreground">
          Nessuna riga {filtered ? "con questi filtri" : ""}.
        </p>
      ) : (
        <>
          <div className="rounded-xl border">
            <Table aria-label="Registro degli accessi">
              <TableHeader className="bg-muted">
                <TableRow>
                  {["Data e ora", "Chi", "Che cosa", "Pagina"].map((label) => (
                    <TableHead scope="col" key={label}>
                      {label}
                    </TableHead>
                  ))}
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.items.map((entry) => {
                  const href = entityHref(entry);
                  return (
                    <TableRow key={entry.id}>
                      <TableCell>{dateTime.format(new Date(entry.at))}</TableCell>
                      <TableCell className="whitespace-normal wrap-anywhere">
                        {actorLabel(entry)}
                      </TableCell>
                      <TableCell className="whitespace-normal">
                        {AUDIT_ACTIONS[entry.action] ?? entry.action}
                      </TableCell>
                      <TableCell>
                        {href ? (
                          <Link href={href} className={LINK}>
                            {entry.entity_type === "caregiver" ? "Badante" : "Richiesta"}
                          </Link>
                        ) : (
                          "—"
                        )}
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </div>
          <div className="flex flex-wrap items-center justify-end gap-3 text-sm">
            <span className="mr-auto" role="status">
              Pagina {page} di {Math.ceil(data.total / SIZE)} · {data.total} righe
            </span>
            <Button variant="outline" disabled={page === 1} onClick={() => setPage(page - 1)}>
              Precedente
            </Button>
            <Button
              variant="outline"
              disabled={page * SIZE >= data.total}
              onClick={() => setPage(page + 1)}
            >
              Successiva
            </Button>
          </div>
        </>
      )}
    </div>
  );
}

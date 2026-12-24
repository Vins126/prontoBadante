"use client";

import Link from "next/link";

import { formatDateIt, QUALIFICATION_TYPE_LABELS } from "@/components/caregiver/labels";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { api, unwrap, useApi } from "@/lib/api/client";

/** New compatible caregivers, checks, silent families and expiring certificates. Nothing to do: nothing is shown. */
export function TodoList() {
  const { data, error, refetch } = useApi(
    async (signal) => unwrap(await api.GET("/todo", { signal, cache: "no-store" })),
    [],
  );

  if (error) {
    return (
      <div className="flex flex-wrap items-center gap-3">
        <p role="alert" className="text-base text-destructive">
          Da fare oggi: {error.message}
        </p>
        <Button variant="outline" size="lg" onClick={refetch}>
          Riprova
        </Button>
      </div>
    );
  }

  const today = new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Rome" });
  const items = [
    ...(data?.compatible_caregivers ?? []).map((item) => ({
      key: `compatible-${item.request_id}`,
      href: `/operatore/richieste/${item.request_id}`,
      title: `Rifai la ricerca per ${item.requester_name}`,
      detail: `Prima non c'era nessuno. ${
        item.caregiver_names.length === 1
          ? "Nuova badante compatibile"
          : `Nuove badanti compatibili (${item.caregiver_names.length})`
      }: ${item.caregiver_names.slice(0, 3).join(", ")}${item.caregiver_names.length > 3 ? "…" : "."}`,
    })),
    ...(data?.follow_ups ?? []).map((item) => ({
      key: `check-${item.request_id}`,
      href: `/operatore/richieste/${item.request_id}`,
      title: `Chiedi a ${item.requester_name} come va`,
      detail: `Con ${item.caregiver_name} dal ${formatDateIt(item.accepted_on)}: è il controllo dei 30 giorni.`,
    })),
    ...(data?.unanswered_proposals ?? []).map((item) => ({
      key: `answer-${item.request_id}`,
      href: `/operatore/richieste/${item.request_id}`,
      title: `Richiama ${item.requester_name}`,
      detail: `Aspettiamo una risposta alla proposta. Ultimo contatto: ${formatDateIt(item.last_contact_on)}.`,
    })),
    ...(data?.expiring_qualifications ?? []).map((item) => ({
      key: `expiry-${item.caregiver_id}-${item.type}-${item.expires_on}`,
      href: `/operatore/badanti/${item.caregiver_id}`,
      title: `Chiedi a ${item.caregiver_name} il rinnovo`,
      detail: `${QUALIFICATION_TYPE_LABELS[item.type]}: ${
        item.expires_on < today ? "scaduta" : "scade"
      } il ${formatDateIt(item.expires_on)}.`,
    })),
  ];
  if (items.length === 0) return null;

  return (
    <Card className="gap-0 py-0 text-base">
      <h2 className="border-b px-4 py-3 text-lg font-bold">Da fare oggi ({items.length})</h2>
      <ul aria-label="Da fare oggi" className="max-h-96 divide-y overflow-y-auto">
        {items.map(({ key, href, title, detail }) => (
          <li key={key} className="px-4 py-3">
            <Link
              href={href}
              className="inline-flex min-h-11 items-center text-lg font-bold wrap-anywhere text-brand underline underline-offset-4"
            >
              {title}
            </Link>
            <p className="wrap-anywhere">{detail}</p>
          </li>
        ))}
      </ul>
    </Card>
  );
}

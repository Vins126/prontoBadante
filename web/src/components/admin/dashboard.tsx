"use client";

import { CheckCheck, CircleDollarSign, Clock3, UsersRound } from "lucide-react";

import { api, unwrap, useApi, type components } from "@/lib/api/client";
import { requestStatusLabel } from "@/lib/labels";
import { LoadState, usd } from "./common";

const caregiverLabels: Record<components["schemas"]["CaregiverStatus"], string> = {
  active: "Attive",
  candidate: "Candidate",
  busy: "Occupate",
  suspended: "Sospese",
  rejected: "Non approvate",
};

function ByStatus({
  title,
  labels,
  counts,
}: {
  title: string;
  labels: Record<string, string>;
  counts: Record<string, number>;
}) {
  const total = Object.values(counts).reduce((sum, n) => sum + n, 0);
  return (
    <article className="rounded-xl border p-5">
      <h3 className="mb-3 flex items-center justify-between text-lg font-bold">
        {title} <span className="text-2xl tabular-nums">{total}</span>
      </h3>
      <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
        {Object.entries(labels).map(([key, label]) => {
          const n = counts[key] ?? 0;
          return (
            <div key={key} className="grid grid-cols-[1fr_auto] items-end gap-x-2 gap-y-1">
              <dt>{label}</dt>
              <dd className="font-bold tabular-nums">{n}</dd>
              <div aria-hidden className="col-span-2 h-1 overflow-hidden rounded-full bg-muted">
                <div
                  className="h-full rounded-full bg-brand"
                  style={{ width: total ? (n / total) * 100 + "%" : "0%" }}
                />
              </div>
            </div>
          );
        })}
      </dl>
    </article>
  );
}

export function Dashboard() {
  const { data, error, refetch } = useApi(
    async (signal) => unwrap(await api.GET("/admin/dashboard", { signal })),
    [],
  );
  if (!data) return <LoadState error={error} refetch={refetch} />;
  const rate = data.acceptance_rate;
  const seconds = data.avg_match_latency_s;
  const metrics = [
    {
      label: "Abbinamenti",
      icon: UsersRound,
      value: data.matches_last_30d,
      note: "Ultimi 30 giorni",
    },
    {
      label: "Accettazione",
      icon: CheckCheck,
      value:
        rate === null
          ? "—"
          : rate.toLocaleString("it-IT", { style: "percent", maximumFractionDigits: 1 }),
      note: "Su accettazioni e rifiuti",
    },
    {
      label: "Costo dell'AI",
      icon: CircleDollarSign,
      value: usd.format(Number(data.llm_cost_usd_last_30d)),
      note: "Ultimi 30 giorni",
    },
    {
      label: "Tempo medio",
      icon: Clock3,
      value: seconds === null ? "—" : seconds.toLocaleString("it-IT") + " s",
      note: "Abbinamenti completati",
    },
  ];
  return (
    <section aria-label="Riepilogo" className="space-y-4">
      <h2 className="sr-only">Riepilogo</h2>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {metrics.map(({ label, icon: Icon, value, note }) => (
          <article className="rounded-xl bg-secondary p-4" key={label}>
            <h3 className="flex items-center justify-between gap-2 font-bold">
              {label}
              <Icon aria-hidden className="size-5 text-brand" />
            </h3>
            <p className="my-1 text-2xl font-bold tabular-nums text-brand wrap-anywhere">{value}</p>
            <p className="text-sm text-muted-foreground">{note}</p>
          </article>
        ))}
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <ByStatus title="Badanti" labels={caregiverLabels} counts={data.caregivers_by_status} />
        <ByStatus title="Richieste" labels={requestStatusLabel} counts={data.requests_by_status} />
      </div>
    </section>
  );
}

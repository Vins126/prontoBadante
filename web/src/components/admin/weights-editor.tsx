"use client";

import { useState } from "react";

import { useStaffDraft } from "@/components/staff/use-staff-draft";
import { Button } from "@/components/ui/button";
import { api, unwrap, useApi, useApiMutation, type components } from "@/lib/api/client";
import { dateTime, LoadState } from "./common";
import { WeightsPreview } from "./weights-preview";

type Version = components["schemas"]["WeightsOut"];
const criteria: Record<components["schemas"]["SoftCriterion"], [string, string]> = {
  skills_fit: ["Competenze", "Copertura dei bisogni di assistenza indicati."],
  experience: ["Esperienza", "Anni di lavoro in situazioni simili."],
  language: ["Lingua", "Facilità di comunicazione con la persona assistita."],
  habits: ["Abitudini", "Compatibilità con la dieta e le abitudini in cucina."],
  religious_respect: [
    "Rispetto delle pratiche",
    "Disponibilità a sostenere le pratiche religiose della persona assistita.",
  ],
  intimate_care_preference: ["Assistenza intima", "Preferenza espressa per la cura della persona."],
  proximity: ["Vicinanza", "Distanza tra i comuni della badante e della famiglia."],
  qualifications: ["Qualifiche", "Titoli professionali verificati dagli operatori."],
};

const isWeights = (value: unknown): value is Version["weights"] =>
  typeof value === "object" &&
  value !== null &&
  Object.keys(criteria).every((key) => typeof (value as Version["weights"])[key] === "number");

const percent = new Intl.NumberFormat("it-IT", { style: "percent", maximumFractionDigits: 3 });

// The weights endpoint only exposes the active version. Read publication events
// on demand, keeping unrelated audit entries out of the rendered history.
function History({ active }: { active: Version }) {
  const [page, setPage] = useState(1);
  const size = 200;
  const { data, error, refetch, isValidating } = useApi(
    async (signal) => {
      const audit = unwrap(
        await api.GET("/admin/audit", { signal, params: { query: { page, size } } }),
      );
      return {
        older: page * size < audit.total,
        entries: audit.items.filter(
          (e) =>
            e.action === "admin.weights_created" &&
            e.entity_type === "scoring_weights" &&
            Number(e.entity_id) < active.version,
        ),
      };
    },
    [page],
    { enabled: active.version > 2 },
  );
  if (error || isValidating) return <LoadState error={error} refetch={refetch} />;
  return (
    <div className="space-y-2 py-3 text-sm">
      <ul className="space-y-2">
        <li className="font-bold text-brand">
          Versione {active.version} · Attiva · {dateTime.format(new Date(active.created_at))}
        </li>
        {data?.entries.map((e) => (
          <li key={e.id}>
            Versione {e.entity_id} · {dateTime.format(new Date(e.at))}
          </li>
        ))}
        {active.version > 1 && <li>Versione 1 · Iniziale</li>}
      </ul>
      {data && (page > 1 || data.older) && (
        <div className="flex flex-wrap gap-2">
          {!data.entries.length && <p>Nessuna modifica in questa pagina del registro.</p>}
          <Button variant="outline" disabled={page === 1} onClick={() => setPage(page - 1)}>
            Più recenti
          </Button>
          <Button variant="outline" disabled={!data.older} onClick={() => setPage(page + 1)}>
            Più vecchie
          </Button>
        </div>
      )}
    </div>
  );
}

export function WeightsEditor() {
  const { data, error, refetch } = useApi(
    async (signal) => unwrap(await api.GET("/admin/weights", { signal })),
    [],
  );
  if (!data) return <LoadState error={error} refetch={refetch} />;
  return <Editor initial={data} />;
}

function Editor({ initial }: { initial: Version }) {
  const [active, setActive] = useState(initial);
  // The version is part of the key: a draft never lands on top of weights someone else published.
  const [weights, setWeights] = useStaffDraft(
    `weights:${active.version}`,
    active.weights,
    isWeights,
  );
  const [history, setHistory] = useState(false);
  const save = useApiMutation(async (weights: Version["weights"]) =>
    unwrap(await api.PUT("/admin/weights", { body: { weights } })),
  );
  const preview = useApiMutation(async (weights: Version["weights"]) =>
    unwrap(await api.POST("/admin/weights/preview", { body: { weights } })),
  );
  const total = Object.values(weights).reduce((sum, value) => sum + value, 0);
  const valid = Math.abs(total - 1) <= 0.001 + Object.keys(criteria).length * Number.EPSILON;
  const dirty = Object.keys(criteria).some((key) => weights[key] !== active.weights[key]);

  async function publish() {
    if (!valid || !dirty || save.isPending) return;
    try {
      const next = await save.mutate(weights);
      preview.reset();
      setWeights(undefined);
      setActive(next);
    } catch {
      // The mutation keeps the error for inline feedback. Preserve the draft.
    }
  }

  return (
    <div className="space-y-5 rounded-xl border p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-bold text-brand">Versione attiva {active.version}</p>
        <Button variant="outline" aria-expanded={history} onClick={() => setHistory(!history)}>
          Cronologia versioni
        </Button>
      </div>
      {history && <History key={active.version} active={active} />}
      <p className="text-sm text-muted-foreground">
        Distribuisci il 100% tra i criteri. I nuovi pesi si applicano solo agli abbinamenti futuri.
      </p>
      <fieldset className="grid gap-x-10 gap-y-5 md:grid-cols-2" disabled={save.isPending}>
        <legend className="sr-only">Peso percentuale per criterio</legend>
        {Object.entries(criteria).map(([key, [label, hint]]) => (
          <div className="flex flex-col" key={key}>
            <div className="flex justify-between gap-2 font-bold">
              <label htmlFor={key}>{label}</label>
              <span className="text-brand tabular-nums">{percent.format(weights[key])}</span>
            </div>
            <p className="mb-1 text-sm text-muted-foreground" id={key + "-hint"}>
              {hint}
            </p>
            <input
              type="range"
              min="0"
              max="1"
              step="0.001"
              id={key}
              aria-describedby={key + "-hint"}
              aria-valuetext={percent.format(weights[key])}
              className="mt-auto h-6 w-full cursor-pointer accent-brand"
              value={weights[key]}
              onChange={(event) => {
                save.reset();
                preview.reset();
                setWeights({ ...weights, [key]: event.target.valueAsNumber });
              }}
            />
          </div>
        ))}
      </fieldset>
      <div className="flex flex-wrap items-center gap-3 border-t pt-4">
        <p
          aria-live="polite"
          className={valid ? "mr-auto font-bold text-brand" : "mr-auto font-bold text-destructive"}
        >
          Totale {percent.format(total)}
          {!valid && " · Porta il totale al 100%."}
        </p>
        <Button
          disabled={!dirty || save.isPending}
          variant="outline"
          onClick={() => {
            save.reset();
            preview.reset();
            setWeights(undefined);
          }}
        >
          Ripristina
        </Button>
        <Button
          disabled={!valid || !dirty || save.isPending || preview.isPending}
          variant="outline"
          onClick={() => void preview.mutate(weights).catch(() => {})}
        >
          {preview.isPending ? "Calcolo…" : "Prova sulle ricerche fatte"}
        </Button>
        <Button disabled={!valid || !dirty || save.isPending} onClick={publish}>
          {save.isPending ? "Salvataggio…" : "Salva nuova versione"}
        </Button>
      </div>
      {preview.error && (
        <p role="alert" className="text-destructive">
          {preview.error.message}
        </p>
      )}
      {preview.data && <WeightsPreview searches={preview.data.searches} />}
      {save.error && (
        <p role="alert" className="text-destructive">
          {save.error.status === 422
            ? "Pesi non validi. Assegna a ogni criterio un peso pari o superiore a zero e verifica che il totale sia 100%."
            : save.error.message}
        </p>
      )}
      {save.data && (
        <p role="status" className="text-brand">
          Versione {save.data.version} salvata.
        </p>
      )}
    </div>
  );
}

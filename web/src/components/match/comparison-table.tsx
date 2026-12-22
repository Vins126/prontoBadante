import type { ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { cn } from "@/lib/utils";

import { CRITERIA, formatDistance, formatPercent, type MatchCandidateOut } from "./labels";

interface ComparisonTableProps {
  /** In the order of the ranking. No column stands out: the operator decides. */
  candidates: MatchCandidateOut[];
  choosing: boolean;
  pending: boolean;
  /** The one clicked while choosing, then the one saved. */
  chosenId: string | null;
  /** Ids of the caregivers the family did not accept: they cannot be chosen again. */
  declinedIds: ReadonlySet<string>;
  /** Ids of those who said no to this request. The operator can still ask them again. */
  unavailableIds: ReadonlySet<string>;
  onChoose: (candidateId: string) => void;
}

const ROW = "block border-t p-4 md:table-row md:p-0";
const ROW_HEADER = "block pb-2 text-left align-top font-bold md:table-cell md:w-44 md:p-4";
const CELL = "block py-1.5 align-top md:table-cell md:p-4";

/**
 * One row per criterion on which the caregivers differ. On a phone every row becomes a block with
 * the caregivers one under the other: the explicit roles keep it a table for screen readers, which
 * browsers forget once `display` changes.
 */
export function ComparisonTable({
  candidates,
  choosing,
  pending,
  chosenId,
  declinedIds,
  unavailableIds,
  onChoose,
}: ComparisonTableProps) {
  const criteria = CRITERIA.filter(({ key }) => candidates.some((c) => c.criterion_scores[key]));
  const isEqual = (key: string) =>
    candidates.length > 1 &&
    candidates.every(
      (c) => c.criterion_scores[key]?.score === candidates[0].criterion_scores[key]?.score,
    );
  const different = criteria.filter(({ key }) => !isEqual(key));
  const equal = criteria.filter(({ key }) => isEqual(key));
  const tint = (candidate: MatchCandidateOut) => candidate.id === chosenId && "md:bg-accent";

  const row = (label: string, cell: (candidate: MatchCandidateOut) => ReactNode) => (
    <tr role="row" className={ROW} key={label}>
      <th role="rowheader" scope="row" className={ROW_HEADER}>
        {label}
      </th>
      {candidates.map((candidate) => (
        <td role="cell" key={candidate.id} className={cn(CELL, tint(candidate))}>
          <PhoneName>{candidate.caregiver_display_name}</PhoneName>
          {cell(candidate)}
        </td>
      ))}
    </tr>
  );

  return (
    <Card className="gap-0 py-0 text-base">
      <table role="table" className="block w-full table-fixed wrap-anywhere md:table">
        <caption className="sr-only">Confronto tra le badanti proposte</caption>
        <thead role="rowgroup" className="block md:table-header-group">
          <tr role="row" className="block p-4 md:table-row md:p-0">
            <td role="cell" className="hidden md:table-cell md:w-44" />
            {candidates.map((candidate) => {
              const distance = formatDistance(candidate.distance_km);
              return (
                <th
                  role="columnheader"
                  scope="col"
                  key={candidate.id}
                  className={cn(
                    "block py-2 text-left align-top font-normal md:table-cell md:p-4",
                    tint(candidate),
                  )}
                >
                  <span className="flex flex-wrap items-baseline justify-between gap-x-3">
                    <span className="text-lg font-bold">{candidate.caregiver_display_name}</span>
                    <span className="text-2xl font-bold text-brand tabular-nums">
                      {formatPercent(candidate.score_percent)}%
                      <span className="sr-only"> di compatibilità</span>
                    </span>
                  </span>
                  {distance && (
                    <span className="block text-muted-foreground">
                      {Number(candidate.distance_km) === 0 ? "stesso comune" : `a ${distance}`}
                    </span>
                  )}
                  <Situation
                    chosen={!choosing && candidate.id === chosenId}
                    declined={declinedIds.has(candidate.caregiver_id)}
                    unavailable={unavailableIds.has(candidate.caregiver_id)}
                  />
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody role="rowgroup" className="block md:table-row-group">
          {different.map(({ key, label }) =>
            row(label, (candidate) => {
              const score = candidate.criterion_scores[key];
              return score ? <Score {...score} /> : "Non valutato";
            }),
          )}
          {row("Punti di forza", (candidate) => (
            <Points items={candidate.strengths} />
          ))}
          {row("Da verificare", (candidate) => (
            <Points items={candidate.weaknesses} />
          ))}
          {choosing && (
            <tr role="row" className={ROW}>
              <th role="rowheader" scope="row" className={ROW_HEADER}>
                La tua scelta
              </th>
              {candidates.map((candidate) => {
                const pressed = candidate.id === chosenId;
                return (
                  <td role="cell" key={candidate.id} className={cn(CELL, tint(candidate))}>
                    <Button
                      type="button"
                      variant={pressed ? "default" : "outline"}
                      aria-pressed={pressed}
                      disabled={pending || declinedIds.has(candidate.caregiver_id)}
                      onClick={() => onChoose(candidate.id)}
                      className="h-auto min-h-11 w-full border-2 border-brand text-base font-bold whitespace-normal"
                    >
                      Scegli {candidate.caregiver_display_name}
                    </Button>
                  </td>
                );
              })}
            </tr>
          )}
        </tbody>
      </table>
      {equal.length > 0 && (
        <details className="border-t p-4">
          <summary className="cursor-pointer leading-relaxed">
            <strong>Uguali per tutte:</strong>{" "}
            {equal
              .map(
                ({ key, label }) =>
                  `${label.toLowerCase()} ${candidates[0].criterion_scores[key].score} su 5`,
              )
              .join(", ")}
            . <span className="text-brand underline underline-offset-4">Mostra i motivi</span>
          </summary>
          <dl className="mt-3 flex flex-col gap-3">
            {equal.map(({ key, label }) => (
              <div key={key}>
                <dt className="font-bold">{label}</dt>
                {candidates.map((candidate) => (
                  <dd key={candidate.id}>
                    {candidate.caregiver_display_name}: {candidate.criterion_scores[key].reason}
                  </dd>
                ))}
              </div>
            ))}
          </dl>
        </details>
      )}
    </Card>
  );
}

/** On a phone the column headers are far above: each value repeats whose it is. */
function PhoneName({ children }: { children: string }) {
  return (
    <span aria-hidden="true" className="block font-semibold text-muted-foreground md:hidden">
      {children}
    </span>
  );
}

function Situation({
  chosen,
  declined,
  unavailable,
}: {
  chosen: boolean;
  declined: boolean;
  unavailable: boolean;
}) {
  if (chosen) return <Badge className="mt-1 h-7 px-2.5 text-base">Scelta</Badge>;
  if (declined) return <span className="block font-bold">Non accettata dalla famiglia</span>;
  if (unavailable)
    return <span className="block font-bold">Ha detto di no a questa richiesta</span>;
  return null;
}

function Score({ score, reason }: { score: number; reason: string }) {
  return (
    <details>
      <summary className="flex cursor-pointer flex-wrap items-center gap-x-3 gap-y-1">
        <span className="flex w-24 gap-0.5" aria-hidden="true">
          {[1, 2, 3, 4, 5].map((n) => (
            <span
              key={n}
              className={cn("h-2.5 flex-1 rounded-sm", n <= score ? "bg-brand" : "bg-border")}
            />
          ))}
        </span>
        <span>
          <span className="font-semibold tabular-nums">{score} su 5</span>
          <span className="sr-only">, </span>{" "}
          <span className="text-brand underline underline-offset-4">Perché</span>
        </span>
      </summary>
      <p className="mt-1.5">{reason}</p>
    </details>
  );
}

function Points({ items }: { items: string[] }) {
  if (!items.length) return "Nessuno";
  return (
    <ul className="flex list-disc flex-col gap-1.5 pl-5">
      {items.map((item) => (
        <li key={item}>{item}</li>
      ))}
    </ul>
  );
}

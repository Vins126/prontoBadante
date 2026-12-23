import Link from "next/link";

import { formatPercent } from "@/components/match/labels";
import { formatDateIt, shortRequestCode } from "@/components/requests/labels";
import { Badge } from "@/components/ui/badge";
import type { components } from "@/lib/api/client";

type Search = components["schemas"]["MatchPreview"];
type Previewed = Search["caregivers"][number];

const percent = (value: number) => `${formatPercent(String(value))}%`;

function place(caregiver: Previewed): string {
  const { rank_before: before, rank_after: after } = caregiver;
  if (after === null) return "Esce dalle prime tre";
  if (before === null) return `Entra al ${after}º posto`;
  return before === after ? `Resta al ${after}º posto` : `Dal ${before}º al ${after}º posto`;
}

/** The searches where the first three change; the others are only counted. */
export function WeightsPreview({ searches }: { searches: Search[] }) {
  const changed = searches.filter((search) => search.changed);
  const older = searches.filter((search) => search.only_first_three).length;
  const same = searches.filter((search) => !search.changed);
  const most = Math.max(
    0,
    ...same.flatMap((s) => s.caregivers.map((c) => Math.abs(c.percent_after - c.percent_before))),
  );
  return (
    <section aria-labelledby="weights-preview" className="space-y-4 border-t pt-4">
      <h3 id="weights-preview" className="font-bold">
        Che cosa cambierebbe
      </h3>
      <div role="status" className="space-y-1 text-sm">
        {searches.length === 0 ? (
          <p>Non ci sono ancora ricerche su cui provare.</p>
        ) : (
          <>
            <p>
              {changed.length === 0
                ? "Le prime tre badanti resterebbero le stesse, nello stesso ordine, in tutte le ricerche provate"
                : `Le prime tre badanti cambierebbero in ${changed.length} ricerche`}{" "}
              ({searches.length} in tutto).
            </p>
            {same.length > 0 && (
              <p>
                {changed.length ? "Nelle altre la" : "La"} compatibilità si sposta al massimo di{" "}
                {formatPercent(String(most))} punti.
              </p>
            )}
            <p className="text-muted-foreground">
              Si confrontano solo le badanti valutate allora, con i voti di allora. Niente viene
              salvato e nessuna proposta cambia.
              {older > 0 &&
                ` In ${older} ricerche più vecchie sono rimasti solo i voti delle prime tre: lì può cambiare l'ordine, ma nessuna può entrare.`}
            </p>
          </>
        )}
      </div>
      <ul className="grid gap-4 md:grid-cols-2">
        {changed.map((search) => (
          <li key={search.match_id} className="space-y-2 rounded-lg border p-4 text-sm">
            <p>
              <Link
                href={`/operatore/richieste/${search.request_id}`}
                className="font-medium text-primary underline underline-offset-4"
              >
                Richiesta #{shortRequestCode(search.request_id)}
              </Link>
              {search.completed_at &&
                `, ricerca del ${formatDateIt(search.completed_at.slice(0, 10))}`}
            </p>
            <ol className="space-y-1.5">
              {search.caregivers.map((caregiver, index) => (
                <li key={index} className="flex flex-wrap items-center gap-x-2">
                  <span className="font-medium wrap-anywhere">{caregiver.name}</span>
                  <Badge
                    variant={
                      caregiver.rank_before === caregiver.rank_after ? "outline" : "secondary"
                    }
                  >
                    {place(caregiver)}
                  </Badge>
                  <span className="tabular-nums">
                    da {percent(caregiver.percent_before)} a {percent(caregiver.percent_after)}
                  </span>
                </li>
              ))}
            </ol>
          </li>
        ))}
      </ul>
    </section>
  );
}

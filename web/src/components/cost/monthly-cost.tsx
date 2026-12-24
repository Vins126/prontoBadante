import { formatDateIt } from "@/components/caregiver/labels";
import type { components } from "@/lib/api/client";
import { cn } from "@/lib/utils";

type CostEstimate = components["schemas"]["CostEstimateOut"];

const whole = new Intl.NumberFormat("it-IT", { useGrouping: "always", maximumFractionDigits: 0 });
const exact = new Intl.NumberFormat("it-IT", {
  useGrouping: "always",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const COLUMNS = [
  ["pay", "Paga lorda"],
  ["thirteenth", "Tredicesima"],
  ["severance", "TFR"],
  ["contributions", "Contributi"],
  ["total", "Totale"],
] as const;

/** A range, never a quote: what it leaves out and an expired table are always in sight (#113). */
export function MonthlyCost({
  cost,
  showLines = false,
  className,
}: {
  cost: CostEstimate;
  /** The figures of each case, for the operator. */
  showLines?: boolean;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-col gap-3", className)}>
      <p>
        Circa{" "}
        <strong>
          da {whole.format(cost.low)} a {whole.format(cost.high)} euro al mese
        </strong>
        , con la paga minima del contratto nazionale. Dipende dalla formazione della badante e dal
        tipo di assistenza. Comprende paga, tredicesima, TFR (la liquidazione) e contributi.
      </p>
      {cost.expired && (
        <p className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-amber-950">
          <strong>Queste cifre valgono fino al {formatDateIt(cost.valid_to)}.</strong> Il lavoro
          comincia o continua dopo, e quelle nuove non sono ancora qui: il costo vero può essere più
          alto.
        </p>
      )}
      {cost.too_much_for_one && (
        <p className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-amber-950">
          Una sola persona non può coprire tutti questi giorni o queste ore senza riposo: con gli
          straordinari o una seconda persona si spende di più.
        </p>
      )}
      {showLines && (
        <div
          className="overflow-x-auto"
          tabIndex={0}
          role="region"
          aria-label="Dettaglio del costo"
        >
          <table className="w-full min-w-xl text-left">
            <caption className="sr-only">Costo al mese in euro, con la paga minima</caption>
            <thead>
              <tr className="border-b">
                <th scope="col" className="py-2 pr-3">
                  Euro al mese
                </th>
                {COLUMNS.map(([key, label]) => (
                  <th key={key} scope="col" className="px-2 py-2 text-right">
                    {label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {cost.lines.map((line) => (
                <tr key={line.label_it} className="border-b last:border-0">
                  <th scope="row" className="py-2 pr-3 font-normal">
                    {line.label_it}
                  </th>
                  {COLUMNS.map(([key]) => (
                    <td
                      key={key}
                      className={cn(
                        "px-2 py-2 text-right tabular-nums",
                        key === "total" && "font-bold",
                      )}
                    >
                      {exact.format(line[key])}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <details>
        <summary className="min-h-8 cursor-pointer font-bold underline">
          Che cosa non è compreso
        </summary>
        <ul className="mt-2 list-disc space-y-1 pl-5">
          {cost.leaves_out_it.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
        <p className="mt-2 wrap-anywhere">
          Cifre valide dal {formatDateIt(cost.valid_from)} al {formatDateIt(cost.valid_to)}. Fonte:{" "}
          <a href={cost.source} target="_blank" rel="noreferrer" className="underline">
            {cost.source_it}
          </a>
        </p>
      </details>
    </div>
  );
}

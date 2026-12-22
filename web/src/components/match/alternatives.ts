/** Labels and email draft for the closest caregivers of a search with no result. */
import type { components } from "@/lib/api/schema";

import { formatDistance } from "./labels";

export type AlternativesOut = components["schemas"]["AlternativesOut"];
export type AlternativeOut = components["schemas"]["AlternativeOut"];
export type HardFilter = components["schemas"]["HardFilter"];

export const differenceLabel: Record<HardFilter, string> = {
  status_active: "Disponibilità",
  within_distance: "Distanza",
  care_type: "Tipo di assistenza",
  schedule_overlap: "Giorni e orari",
  period: "Periodo",
  pets: "Animali",
  smoking: "Fumo",
  driver: "Guida",
  condition_skills: "Esperienza necessaria",
};

/** Differences that no edit of the request can remove: they depend on the caregiver. */
const CAREGIVER_SIDE: ReadonlySet<HardFilter> = new Set([
  "status_active",
  "within_distance",
  "condition_skills",
]);

export function dependsOnCaregiver(alternative: AlternativeOut): boolean {
  return alternative.differences.some((d) => CAREGIVER_SIDE.has(d.filter));
}

/** Distances are between municipality centres: zero means the same municipality. */
export function whereIt(alternative: AlternativeOut): string {
  return alternative.distance_km === 0
    ? "nello stesso comune"
    : `a circa ${formatDistance(String(alternative.distance_km))}`;
}

function describe(alternative: AlternativeOut): string {
  const lines = alternative.differences
    .filter((d) => !d.health_related)
    .map(
      (d) => `  ${differenceLabel[d.filter]}: richiesto ${d.requested_it}; lei: ${d.offered_it}.`,
    );
  // The email never names a care need: the operator explains it on the phone.
  if (alternative.differences.some((d) => d.health_related)) {
    lines.push("  C'è anche un punto che preferiamo spiegarti a voce.");
  }
  return [`- ${alternative.caregiver_first_name}, ${whereIt(alternative)}.`, ...lines].join("\n");
}

/** Text between the greeting and the signature, which the API adds. */
export function contactDraft(chosen: readonly AlternativeOut[]): string {
  const opening =
    "al momento nessuna badante disponibile rispetta tutti i requisiti della tua richiesta.";
  if (chosen.length === 0) {
    return `${opening}\n\nVorremmo capire insieme a te se qualcosa si può cambiare, per esempio i giorni, gli orari o la data di inizio.`;
  }
  return [
    `${opening} ${chosen.length === 1 ? "C'è però una soluzione vicina" : "Ci sono però alcune soluzioni vicine"} a quello che cerchi:`,
    chosen.map(describe).join("\n\n"),
    "Facci sapere se può andare bene, oppure se vuoi cambiare qualcosa nella richiesta.",
  ].join("\n\n");
}

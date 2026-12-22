/** Italian labels for the match card (spec E3). */
import type { components } from "@/lib/api/schema";

export type MatchOut = components["schemas"]["MatchOut"];
export type MatchCandidateOut = components["schemas"]["MatchCandidateOut"];
export type JobOut = components["schemas"]["JobOut"];
export type ContactChannel = components["schemas"]["ContactChannel"];
export type MatchOutcome = components["schemas"]["MatchOutcome"];
export type FollowUpStatus = components["schemas"]["FollowUpStatus"];

/** Order and labels of the criteria (keys of `criterion_scores`, see api/app/matching/criteria.py). */
export const CRITERIA: readonly { key: string; label: string }[] = [
  { key: "skills_fit", label: "Competenze" },
  { key: "experience", label: "Esperienza" },
  { key: "language", label: "Lingua" },
  { key: "habits", label: "Abitudini e cucina" },
  { key: "religious_respect", label: "Pratiche religiose" },
  { key: "intimate_care_preference", label: "Cura intima" },
  { key: "proximity", label: "Vicinanza" },
  { key: "qualifications", label: "Qualifiche" },
];

export const channelLabel: Record<ContactChannel, string> = {
  email: "email",
  phone: "telefono",
  other: "altro canale",
};

export const outcomeLabel: Record<MatchOutcome, string> = {
  accepted: "La famiglia ha accettato",
  declined: "La famiglia non ha accettato",
  no_answer: "Nessuna risposta",
};

export const followUpLabel: Record<FollowUpStatus, string> = {
  going_well: "Va tutto bene",
  issues: "Ci sono problemi",
  ended: "Rapporto concluso",
};

/** "87,5" from "87.50": percent as the API sends it (decimal string), Italian format. */
export function formatPercent(value: string): string {
  const number = Number(value);
  if (!Number.isFinite(number)) return "–";
  return new Intl.NumberFormat("it-IT", { maximumFractionDigits: 0 }).format(number);
}

export function formatDistance(value: string | null): string | null {
  if (value === null) return null;
  const number = Number(value);
  if (!Number.isFinite(number)) return null;
  return `${new Intl.NumberFormat("it-IT", { maximumFractionDigits: 1 }).format(number)} km`;
}

/** Where the match is in its life: drives which actions the card offers. */
export type MatchStep =
  "running" | "failed" | "empty" | "choose" | "ask" | "send" | "answer" | "follow_up" | "done";

export function matchStep(match: MatchOut): MatchStep {
  if (match.status === "queued" || match.status === "running") return "running";
  if (match.status === "failed") return "failed";
  if (match.candidates.length === 0) return "empty";
  if (match.outcome === "declined") return "choose";
  if (match.selected_candidate_id === null) return "choose";
  if (match.sent_at === null) return match.caregiver_confirmed_at === null ? "ask" : "send";
  if (match.outcome === null || match.outcome === "no_answer") return "answer";
  // Only "ended" closes the placement: after the other checks its end is still to be recorded.
  if (match.outcome === "accepted" && match.follow_up_status !== "ended") return "follow_up";
  return "done";
}

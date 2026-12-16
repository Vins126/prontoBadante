import type { Metadata } from "next";

import { MatchCard } from "@/components/match/match-card";

// Live authenticated data under StaffShell: no static prerendering (same as the request page).
export const instant = false;

export const metadata: Metadata = {
  title: "Proposta di badanti | prontoBadante",
};

export default async function OperatoreMatchPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string; matchId: string }>;
  searchParams: Promise<{ job?: string | string[] }>;
}) {
  const { id, matchId } = await params;
  const { job } = await searchParams;
  return (
    <MatchCard requestId={id} matchId={matchId} jobId={typeof job === "string" ? job : undefined} />
  );
}

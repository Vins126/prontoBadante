import type { Metadata } from "next";
import Link from "next/link";

import { ProposalAnswer } from "@/components/caregiver/proposal-answer";

export const metadata: Metadata = {
  title: "Una proposta di lavoro | prontoBadante",
  // The address carries a personal token: never send it to other sites or index it.
  referrer: "no-referrer",
  robots: { index: false, follow: false },
};

export default function ProposalPage() {
  return (
    <div className="mx-auto flex w-full max-w-2xl flex-1 flex-col gap-5 px-4 py-6 sm:px-6 sm:py-10">
      <header className="flex flex-col gap-1">
        <Link
          href="/"
          className="inline-flex min-h-11 items-center self-start text-lg font-bold text-brand underline-offset-4 hover:underline"
        >
          prontoBadante
        </Link>
        <h1 className="text-3xl font-bold tracking-tight text-foreground">
          Una proposta di lavoro per te
        </h1>
      </header>
      <main className="flex flex-1 flex-col">
        <ProposalAnswer />
      </main>
    </div>
  );
}

import type { Metadata } from "next";
import Link from "next/link";

import { FamilyStatus } from "@/components/family/family-status";

export const metadata: Metadata = {
  title: "Stato della richiesta | prontoBadante",
  // The address can carry a personal token: never send it to other sites or index it.
  referrer: "no-referrer",
  robots: { index: false, follow: false },
};

export default function FamilyStatusPage() {
  return (
    <div className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-6 px-4 py-8 sm:px-6 sm:py-12">
      <header className="flex flex-col gap-1">
        <Link
          href="/"
          className="inline-flex min-h-11 items-center self-start text-lg font-bold text-brand underline-offset-4 hover:underline"
        >
          prontoBadante
        </Link>
        <h1 className="text-3xl font-bold tracking-tight text-foreground">
          Stato della tua richiesta
        </h1>
      </header>
      <main className="flex flex-1 flex-col">
        <FamilyStatus />
      </main>
    </div>
  );
}

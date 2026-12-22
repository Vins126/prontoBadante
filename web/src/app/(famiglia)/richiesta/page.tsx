import type { Metadata } from "next";
import Link from "next/link";

import { FamilyRequestWizard } from "@/components/family/family-request-wizard";

export const metadata: Metadata = {
  title: "Cerco una badante | prontoBadante",
  description:
    "Compila il questionario guidato una domanda alla volta per trovare la badante giusta con l'aiuto di un operatore.",
};

export default function FamilyRequestPage() {
  return (
    <div className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-1 px-4 pt-1 sm:gap-4 sm:px-6 sm:py-5">
      <header className="flex items-center justify-between gap-3">
        <div className="flex flex-col sm:flex-row sm:items-center sm:gap-4">
          <Link
            href="/"
            className="inline-flex min-h-11 items-center text-lg font-bold text-brand underline-offset-4 hover:underline"
          >
            prontoBadante
          </Link>
          <h1 className="sr-only text-2xl font-bold tracking-tight text-foreground sm:not-sr-only">
            Richiesta di assistenza
          </h1>
        </div>
        <Link
          href="/richiesta/stato"
          className="inline-flex min-h-11 items-center rounded-lg px-2 text-base font-bold text-brand underline underline-offset-4 hover:bg-accent"
        >
          Controlla lo stato
        </Link>
      </header>

      <main className="flex flex-1 flex-col">
        <FamilyRequestWizard />
      </main>
    </div>
  );
}

import type { Metadata } from "next";
import Link from "next/link";

import { SimulatedCall } from "@/components/phone/simulated-call";

export const metadata: Metadata = {
  title: "Telefonata di prova | prontoBadante",
  description: "L'assistente automatico ti chiama e tu rispondi dal computer.",
  robots: { index: false },
};

export default function SimulatedCallPage() {
  // Set when the site is built, only where the phone line of the demo runs (infra/README.md).
  const url = process.env.NEXT_PUBLIC_PHONE_DEMO_URL?.trim();

  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-6 px-4 py-4 text-lg leading-relaxed sm:px-6 sm:py-6">
      <Link
        href="/"
        className="inline-flex min-h-11 items-center self-start text-lg font-bold text-brand underline-offset-4 hover:underline"
      >
        prontoBadante
      </Link>
      <h1 className="text-3xl font-extrabold">Telefonata di prova</h1>
      {url ? (
        <>
          <p>
            Rispondi e parla come al telefono. È un assistente automatico: fa una domanda alla volta
            e ripete ogni risposta. Usa solo dati inventati.
          </p>
          <SimulatedCall url={url} />
          <ul className="list-disc space-y-1 pl-6">
            <li>La voce non viene registrata: resta solo quello che confermi.</li>
            <li>Il numero di telefono si scrive con i tasti, poi si preme cancelletto (#).</li>
            <li>Per una persona di&apos; «operatore» o premi zero.</li>
          </ul>
        </>
      ) : (
        <p>
          La telefonata di prova non è attiva su questo sito. Puoi{" "}
          <Link href="/richiesta" className="text-brand underline underline-offset-4">
            fare la richiesta scritta
          </Link>
          .
        </p>
      )}
    </main>
  );
}

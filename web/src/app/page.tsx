import Link from "next/link";
import { Phone } from "lucide-react";

import { ArmchairIllustration } from "@/components/home/armchair-illustration";

const STEPS = [
  {
    title: "Rispondi alle domande",
    text: "Una alla volta, con parole semplici. Non chiediamo diagnosi.",
  },
  {
    title: "Ti chiama un operatore",
    text: "Una persona vera conferma con te i bisogni e gli orari.",
  },
  {
    title: "Ricevi la proposta",
    text: "La controlla sempre un operatore. Decidi tu se accettare.",
  },
];

const MAIN_LINK =
  "inline-flex min-h-16 items-center justify-center rounded-2xl border-2 px-7 text-xl font-bold";
const ON_DARK =
  "focus-visible:outline-3 focus-visible:outline-offset-3 focus-visible:outline-white";
const FOOTER_LINK =
  "inline-flex min-h-11 items-center text-brand underline underline-offset-4 hover:no-underline";

export default function Home() {
  // Set when the site is built. Without a number the page does not mention the phone.
  const phone = process.env.NEXT_PUBLIC_CONTACT_PHONE?.trim();
  // The demo has no real number: the assistant calls in a page instead.
  const simulatedCall = !phone && process.env.NEXT_PUBLIC_PHONE_DEMO_URL?.trim();

  return (
    <div className="flex flex-1 flex-col">
      <header className="bg-[#0a4534] text-white">
        <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center justify-between gap-x-7 px-4 py-2 sm:px-8 sm:py-5">
          <p className="text-2xl font-extrabold">prontoBadante</p>
          <div className="flex flex-wrap items-center gap-x-7 text-base sm:text-lg">
            <Link
              href="/richiesta/stato"
              className={`inline-flex min-h-11 items-center underline underline-offset-4 hover:no-underline ${ON_DARK}`}
            >
              Controlla la tua richiesta
            </Link>
            {phone && (
              <a
                href={`tel:${phone.replace(/[^+\d]/g, "")}`}
                className={`inline-flex min-h-11 items-center gap-2 font-bold hover:underline ${ON_DARK}`}
              >
                <Phone className="size-5" aria-hidden="true" />
                <span className="sr-only">Telefono:</span> {phone}
              </a>
            )}
          </div>
        </div>
      </header>

      <main>
        <div className="bg-[#0a4534] text-white">
          <div className="mx-auto flex w-full max-w-6xl flex-col gap-8 px-4 pt-5 sm:px-8 sm:pt-8 lg:flex-row lg:items-end lg:gap-12">
            <div className="flex flex-1 flex-col gap-5 sm:gap-6 lg:pb-16">
              <h1 className="text-4xl leading-tight font-extrabold text-balance sm:text-5xl">
                Troviamo insieme la badante giusta
              </h1>
              <p className="max-w-lg text-lg leading-relaxed sm:text-xl">
                Rispondi a qualche domanda. Un operatore ti chiama e controlla ogni proposta prima
                di inviartela.
              </p>
              <nav aria-label="Scegli cosa fare" className="flex flex-col gap-4 sm:flex-row">
                <Link
                  href="/richiesta"
                  className={`${MAIN_LINK} ${ON_DARK} border-[#ffc94d] bg-[#ffc94d] text-[#17241e] hover:bg-[#ffd573]`}
                >
                  Cerco una badante
                </Link>
                <Link
                  href="/candidatura"
                  className={`${MAIN_LINK} ${ON_DARK} border-white hover:bg-white/10`}
                >
                  Sono una badante
                </Link>
              </nav>
              {simulatedCall && (
                <a
                  href="/telefonata"
                  target="_blank"
                  rel="noopener"
                  className={`inline-flex min-h-11 items-center gap-2 self-start text-lg font-bold underline underline-offset-4 hover:no-underline ${ON_DARK}`}
                >
                  <Phone className="size-5 shrink-0" aria-hidden="true" />
                  <span>
                    Preferisci parlare? Fatti chiamare{" "}
                    <span className="font-normal">(prova, in una nuova scheda)</span>
                  </span>
                </a>
              )}
            </div>
            <ArmchairIllustration className="mx-auto block w-full max-w-sm lg:mx-0 lg:max-w-lg lg:flex-1" />
          </div>
        </div>

        <section
          aria-labelledby="how-it-works"
          className="mx-auto w-full max-w-6xl px-4 py-10 sm:px-8 sm:py-12"
        >
          <h2 id="how-it-works" className="text-2xl font-extrabold sm:text-3xl">
            Come funziona
          </h2>
          <ol className="mt-6 grid gap-6 md:grid-cols-3 md:gap-8">
            {STEPS.map(({ title, text }, index) => (
              <li key={title} className="flex flex-col gap-1.5">
                <h3 className="text-xl font-bold">
                  {index + 1}. {title}
                </h3>
                <p className="text-lg leading-relaxed">{text}</p>
              </li>
            ))}
          </ol>
        </section>
      </main>

      <footer className="mt-auto border-t">
        <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center gap-x-7 gap-y-1 px-4 py-4 text-base sm:px-8">
          <Link href="/privacy" className={FOOTER_LINK}>
            Privacy
          </Link>
          <Link href="/login?next=/badante" className={FOOTER_LINK}>
            Area badanti
          </Link>
          <Link href="/login" className={FOOTER_LINK}>
            Accesso operatori
          </Link>
          <p className="text-muted-foreground sm:ml-auto">
            Versione dimostrativa: non inserire dati di persone vere.
          </p>
        </div>
      </footer>
    </div>
  );
}

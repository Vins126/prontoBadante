import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "Privacy | prontoBadante",
  description: "Quali dati chiediamo, chi li vede e come usiamo l'intelligenza artificiale.",
};

/**
 * What the system does today, in plain words. Not the legal notice of arts. 13-14 GDPR: the
 * site is a demo without a data controller, and real use would need both (docs/dpia.md). Do not add promises the code does not keep.
 */
export default function PrivacyPage() {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-8 px-4 py-4 text-lg leading-relaxed sm:px-6 sm:py-6">
      <Link
        href="/"
        className="inline-flex min-h-11 items-center self-start text-lg font-bold text-brand underline-offset-4 hover:underline"
      >
        prontoBadante
      </Link>
      <h1 className="text-3xl font-extrabold">I tuoi dati, in parole semplici</h1>
      <div
        role="note"
        className="rounded-xl border-2 border-amber-700/40 bg-amber-50 p-4 text-foreground"
      >
        <p className="font-bold">Questa è una versione dimostrativa.</p>
        <p>
          prontoBadante è un progetto di stage, non un servizio attivo: le persone che vedi sono
          inventate e nessuno viene assistito davvero. Per questo non c&apos;è un titolare del
          trattamento. Non inserire dati di persone vere, nemmeno i tuoi.
        </p>
      </div>

      <Section title="Che cosa chiediamo">
        <li>
          A chi cerca una badante: di che aiuto c&apos;è bisogno, dove, quando e come contattarti.
          Mai diagnosi mediche.
        </li>
        <li>
          Alle badanti: contatti, competenze, qualifiche, lingue, zona e disponibilità per lavorare.
        </li>
        <li>
          A chi vuole solo essere richiamato: nome e telefono. Li cancelliamo dopo la telefonata, o
          dopo 30 giorni.
        </li>
        <li>Non chiediamo nazionalità, religione o origine etnica.</li>
      </Section>

      <Section title="Chi li vede">
        <li>
          I nostri operatori. Il sistema registra quando aprono una richiesta o il profilo di una
          badante.
        </li>
        <li>
          La famiglia riceve solo il nome e la disponibilità della badante proposta, senza cognome.
        </li>
      </Section>

      <Section title="L'intelligenza artificiale">
        <li>
          Aiuta a confrontare la richiesta con le badanti disponibili. Non riceve nomi, indirizzi,
          email o numeri di telefono.
        </li>
        <li>
          Legge anche le note libere, dopo che ne abbiamo tolto i contatti: non scriverci nomi di
          altre persone.
        </li>
        <li>Propone soltanto: la scelta è sempre di una persona.</li>
      </Section>

      <Section title="Che cosa resta su questo dispositivo">
        <li>I cookie che servono per accedere. Nessun cookie pubblicitario.</li>
        <li>
          Le risposte del modulo finché la pagina è aperta. Restano più a lungo, per 7 giorni, solo
          se scegli «Continua più tardi».
        </li>
      </Section>

      <Section title="Per quanto tempo">
        <li>
          Cancelliamo la richiesta di una famiglia 12 mesi dopo la chiusura e la candidatura non
          accettata di una badante dopo 6 mesi.
        </li>
        <li>
          Della richiesta restano solo dati senza nomi né luoghi, per capire se le proposte
          funzionano.
        </li>
      </Section>

      <Section title="Se cambi idea">
        <li>
          Dalla{" "}
          <Link href="/richiesta/stato" className="font-bold text-brand underline">
            pagina della tua richiesta
          </Link>{" "}
          puoi annullarla e ritirare il consenso finché la ricerca non è iniziata. Dopo, ci pensa
          l&apos;operatore.
        </li>
      </Section>
    </main>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-2">
      <h2 className="text-2xl font-bold">{title}</h2>
      <ul className="list-disc space-y-2 pl-6">{children}</ul>
    </section>
  );
}

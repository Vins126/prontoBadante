"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Phone, PhoneOff } from "lucide-react";

import { startCall, type CallEnd, type PhoneCall } from "./phone-call";

type State = "ringing" | "answering" | "talking" | "hung-up" | CallEnd;

const KEYS = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "*", "0", "#"];
const KEY_NAMES: Record<string, string> = { "*": "asterisco", "#": "cancelletto" };

const ENDINGS: Record<Exclude<State, "ringing" | "answering" | "talking">, [string, string]> = {
  end: [
    "Telefonata finita",
    "Se hai lasciato un numero, l'operatore trova quello che hai confermato tra le persone da richiamare.",
  ],
  person: [
    "Qui risponderebbe un operatore",
    "Nel servizio vero squillerebbe il telefono di una persona. La prova finisce qui.",
  ],
  "hung-up": [
    "Hai riagganciato",
    "Se avevi già confermato un numero, l'operatore lo trova tra le persone da richiamare.",
  ],
  dropped: ["È caduta la linea", "Le risposte già confermate non vanno perse. Puoi riprovare."],
  "no-microphone": [
    "Non sento il microfono",
    "Permetti a questa pagina di usare il microfono nelle impostazioni del browser, poi riprova.",
  ],
  unreachable: [
    "L'assistente non risponde",
    "Il servizio delle telefonate di prova è spento o sta partendo. Riprova tra un minuto.",
  ],
};

const ROUND =
  "inline-flex min-h-16 items-center justify-center gap-3 rounded-full px-8 text-xl font-bold text-white focus-visible:outline-3 focus-visible:outline-offset-3 focus-visible:outline-white";

/** A phone in a page: the assistant calls, whoever answers talks through the microphone. */
export function SimulatedCall({ url }: { url: string }) {
  const [state, setState] = useState<State>("ringing");
  const [pressed, setPressed] = useState("");
  const call = useRef<PhoneCall | null>(null);

  useEffect(() => () => call.current?.hangUp(), []);

  function answer() {
    setState("answering");
    setPressed("");
    call.current = startCall(url, { onAnswer: () => setState("talking"), onEnd: setState });
  }
  function hangUp() {
    call.current?.hangUp();
    setState("hung-up");
  }
  function press(key: string) {
    call.current?.press(key);
    setPressed((keys) => (keys + key).slice(-16));
  }

  const ending =
    state === "ringing" || state === "answering" || state === "talking" ? null : ENDINGS[state];

  return (
    <section
      aria-label="Telefonata di prova"
      className="mx-auto flex w-full max-w-sm flex-col items-center gap-5 rounded-3xl bg-[#0a4534] px-6 py-6 text-center text-white"
    >
      <div role="status" className="flex flex-col gap-2">
        <h2 className="text-2xl font-extrabold">{ending ? ending[0] : "prontoBadante"}</h2>
        <p className="text-lg leading-relaxed">
          {ending?.[1]}
          {state === "ringing" && "ti sta chiamando…"}
          {state === "answering" && "Un momento: se il browser lo chiede, permetti il microfono."}
          {state === "talking" && "In linea con l'assistente automatico"}
        </p>
      </div>

      {state === "ringing" && (
        <button
          type="button"
          onClick={answer}
          className={`${ROUND} bg-[#1a7f4b] hover:bg-[#166d40]`}
        >
          <Phone className="size-6 motion-safe:animate-bounce" aria-hidden="true" /> Rispondi
        </button>
      )}

      {state === "talking" && (
        <div className="flex flex-col items-center gap-2">
          <p className="min-h-8 font-mono text-2xl tracking-widest" aria-hidden="true">
            {pressed}
          </p>
          <div role="group" aria-label="Tastiera" className="grid grid-cols-3 gap-x-4 gap-y-2">
            {KEYS.map((key) => (
              <button
                key={key}
                type="button"
                aria-label={KEY_NAMES[key]}
                onClick={() => press(key)}
                className="size-14 rounded-full border-2 border-white/50 text-2xl font-bold hover:bg-white/10 focus-visible:outline-3 focus-visible:outline-white"
              >
                {key}
              </button>
            ))}
          </div>
        </div>
      )}

      {(state === "answering" || state === "talking") && (
        <button
          type="button"
          onClick={hangUp}
          className={`${ROUND} bg-[#b42318] hover:bg-[#912018]`}
        >
          <PhoneOff className="size-6" aria-hidden="true" /> Riaggancia
        </button>
      )}

      {ending && (
        <>
          <button
            type="button"
            onClick={answer}
            className={`${ROUND} bg-[#1a7f4b] hover:bg-[#166d40]`}
          >
            <Phone className="size-6" aria-hidden="true" /> Richiama
          </button>
          <Link
            href="/operatore"
            className="inline-flex min-h-11 items-center text-lg underline underline-offset-4 hover:no-underline"
          >
            Guarda che cosa vede l&apos;operatore
          </Link>
        </>
      )}
    </section>
  );
}

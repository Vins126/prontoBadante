"use client";

import { useEffect, useRef, useState } from "react";
import { Trash2 } from "lucide-react";

import { FORM_PANEL_CLASS } from "@/components/form/form-actions";
import { Button } from "@/components/ui/button";

import { HEADING_CLASS } from "./question-steps";
import { KEPT_DRAFT_DAYS } from "./storage";

const BUTTON_CLASS = "min-h-14 px-6 text-lg font-bold whitespace-normal";
const OUTLINE_CLASS = `${BUTTON_CLASS} border-2 border-brand text-brand hover:bg-accent hover:text-brand`;

interface ContinueLaterScreenProps {
  /** The answers are already saved on this device. */
  kept: boolean;
  /** False when the browser refuses to save. */
  onKeep: () => boolean;
  onDelete: () => void;
  onClose: () => void;
}

/** Explains what saving means before anything is written: the device may be shared. */
export function ContinueLaterScreen({ kept, onKeep, onDelete, onClose }: ContinueLaterScreenProps) {
  const headingRef = useRef<HTMLHeadingElement>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    headingRef.current?.focus();
  }, [kept]);

  if (kept) {
    return (
      <div className="flex flex-col gap-5 pb-4 sm:pb-6">
        <h2 ref={headingRef} tabIndex={-1} className={HEADING_CLASS}>
          Le risposte sono salvate
        </h2>
        <div className="flex flex-col gap-3 text-lg leading-relaxed">
          <p>
            Puoi chiudere la pagina. Per continuare, torna qui{" "}
            <strong>da questo dispositivo</strong> entro {KEPT_DRAFT_DAYS} giorni: ripartirai da
            questa domanda.
          </p>
          <p>La richiesta non è ancora stata inviata.</p>
        </div>
        <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap">
          <Button type="button" onClick={onClose} className={BUTTON_CLASS}>
            Continua adesso
          </Button>
          <Button type="button" variant="outline" onClick={onDelete} className={OUTLINE_CLASS}>
            <Trash2 className="size-5" aria-hidden="true" />
            Cancella le risposte salvate
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-5 pb-4 sm:pb-6">
      <h2 ref={headingRef} tabIndex={-1} className={HEADING_CLASS}>
        Vuoi continuare più tardi?
      </h2>
      <div className="flex flex-col gap-3 text-lg leading-relaxed">
        <p>
          Salviamo le risposte <strong>solo su questo dispositivo</strong>, per {KEPT_DRAFT_DAYS}{" "}
          giorni. Si cancellano quando invii la richiesta o quando lo chiedi tu.
        </p>
        <p>
          Chi usa questo dispositivo potrà leggerle, anche quelle sulla salute. Non salvarle su un
          computer pubblico o di altri.
        </p>
      </div>
      {failed && (
        <p role="alert" className="text-lg font-medium text-destructive">
          Questo browser non permette di salvare le risposte. Tieni aperta la pagina per non
          perderle.
        </p>
      )}
      <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap">
        <Button type="button" onClick={() => setFailed(!onKeep())} className={BUTTON_CLASS}>
          Salva su questo dispositivo
        </Button>
        <Button type="button" variant="outline" onClick={onClose} className={OUTLINE_CLASS}>
          Non salvare
        </Button>
      </div>
    </div>
  );
}

interface ResumeScreenProps {
  onResume: () => void;
  onDelete: () => void;
}

/** Shown on return. It names nobody: whoever opens the page may not be who saved the answers. */
export function ResumeScreen({ onResume, onDelete }: ResumeScreenProps) {
  return (
    <div className={FORM_PANEL_CLASS}>
      <div className="flex flex-col gap-5 pt-4 pb-4 sm:pt-0 sm:pb-6">
        <h2 className={HEADING_CLASS}>Vuoi continuare la richiesta?</h2>
        <p className="text-lg leading-relaxed">
          Su questo dispositivo ci sono risposte salvate e non ancora inviate.
        </p>
        <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap">
          <Button type="button" onClick={onResume} className={BUTTON_CLASS}>
            Continua da dove eri
          </Button>
          <Button type="button" variant="outline" onClick={onDelete} className={OUTLINE_CLASS}>
            <Trash2 className="size-5" aria-hidden="true" />
            Cancella e ricomincia
          </Button>
        </div>
      </div>
    </div>
  );
}

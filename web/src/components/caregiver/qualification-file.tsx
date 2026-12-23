"use client";

import { useId, useRef } from "react";
import { FileText, Trash2, Upload } from "lucide-react";

import { Button } from "@/components/ui/button";
import { API_BASE_URL, ApiError, api, unwrap, unwrapVoid } from "@/lib/api/client";

import { formatDateIt } from "@/components/requests/labels";
import type { OwnCaregiver } from "./own-profile-state";

const MAX_BYTES = 10 * 1024 * 1024;

type Item = OwnCaregiver["qualifications"][number];

interface QualificationFileProps {
  item: Item;
  /** Of the qualification, for screen readers. */
  name: string;
  disabled: boolean;
  /** Runs an action with the page's own waiting and error messages, then reads the profile again. */
  run: (action: () => Promise<void>, done: string) => void;
}

async function send(id: string, file: File) {
  if (file.size > MAX_BYTES) {
    throw new ApiError("Il file supera i 10 MB. Prova con una foto.", { status: 413 });
  }
  const bytes = await file.arrayBuffer();
  unwrap(
    await api.PUT("/caregivers/me/qualifications/{qualification_id}/document", {
      params: { path: { qualification_id: id } },
      headers: { "Content-Type": "application/octet-stream" },
      body: "", // the contract calls it text: the bytes go as they are
      bodySerializer: () => bytes,
    }),
  );
}

async function remove(id: string) {
  unwrapVoid(
    await api.DELETE("/caregivers/me/qualifications/{qualification_id}/document", {
      params: { path: { qualification_id: id } },
    }),
  );
}

/** The photo or PDF of a qualification: send, open, change, take away. */
export function QualificationFile({ item, name, disabled, run }: QualificationFileProps) {
  const input = useRef<HTMLInputElement>(null);
  const hintId = useId();
  const { document: file, accepts_document: open } = item;
  if (!file && !open) return null;

  return (
    <div className="flex flex-col gap-2 border-t border-border pt-2">
      {file && (
        <p>
          <a
            href={`${API_BASE_URL}/caregivers/me/qualifications/${item.id}/document`}
            target="_blank"
            rel="noopener"
            className="inline-flex min-h-11 items-center gap-1.5 font-bold text-brand underline underline-offset-4"
          >
            <FileText className="size-4" aria-hidden="true" /> Apri il documento
            <span className="sr-only"> di {name}, in una nuova scheda</span>
          </a>{" "}
          <span className="text-muted-foreground">
            caricato il {formatDateIt(file.uploaded_at)}
          </span>
        </p>
      )}
      {open && (
        <>
          <p id={hintId} className="text-muted-foreground">
            Una foto o un PDF, fino a 10 MB. Lo vede solo il nostro personale. Se c&apos;è scritta
            la cittadinanza puoi coprirla: non ci serve. Porta comunque l&apos;originale
            all&apos;incontro.
          </p>
          <div className="flex flex-wrap gap-2">
            <input
              ref={input}
              type="file"
              accept="application/pdf,image/jpeg,image/png"
              aria-label={`Documento di ${name}`}
              className="sr-only"
              tabIndex={-1}
              disabled={disabled}
              onChange={(event) => {
                const chosen = event.target.files?.[0];
                event.target.value = ""; // the same file can be chosen again after an error
                if (chosen) run(() => send(item.id, chosen), "Documento caricato.");
              }}
            />
            <Button
              type="button"
              variant="outline"
              size="lg"
              disabled={disabled}
              aria-describedby={hintId}
              onClick={() => input.current?.click()}
              className="min-h-11 gap-1.5 text-base"
            >
              <Upload className="size-4" aria-hidden="true" />
              {file ? "Cambia il documento" : "Carica il documento"}
              <span className="sr-only"> di {name}</span>
            </Button>
            {file && (
              <Button
                type="button"
                variant="outline"
                size="lg"
                disabled={disabled}
                onClick={() => run(() => remove(item.id), "Documento tolto.")}
                className="min-h-11 gap-1.5 text-base"
              >
                <Trash2 className="size-4" aria-hidden="true" /> Togli il documento
                <span className="sr-only"> di {name}</span>
              </Button>
            )}
          </div>
        </>
      )}
    </div>
  );
}

"use client";

import { useRouter } from "next/navigation";
import { useId, useState, type FormEvent } from "react";
import Link from "next/link";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  API_BASE_URL,
  api,
  toApiError,
  unwrap,
  unwrapVoid,
  type components,
} from "@/lib/api/client";

import { useStaffUser } from "./staff-shell";

type DataCopy = components["schemas"]["PersonalDataOut"];
type Kind = "request" | "caregiver";

const CONFIRM_WORD = "CANCELLA";

const TEXT: Record<Kind, { intro: string; erase: string; list: string; file: string }> = {
  request: {
    intro: "Se la famiglia chiede una copia dei suoi dati, o di cancellarli.",
    erase:
      "Si cancellano la richiesta, i dati della famiglia e della persona assistita, le ricerche e le note.",
    list: "/operatore",
    file: "dati-famiglia",
  },
  caregiver: {
    intro: "Se la badante chiede una copia dei suoi dati, o di cancellarli.",
    erase:
      "Si cancellano il profilo, le qualifiche, l'account e il suo posto nelle ricerche già fatte.",
    list: "/operatore/badanti",
    file: "dati-badante",
  },
};

async function fetchCopy(kind: Kind, id: string): Promise<DataCopy> {
  return kind === "request"
    ? unwrap(
        await api.GET("/admin/requests/{request_id}/personal-data", {
          params: { path: { request_id: id } },
        }),
      )
    : unwrap(
        await api.GET("/admin/caregivers/{caregiver_id}/personal-data", {
          params: { path: { caregiver_id: id } },
        }),
      );
}

async function erase(kind: Kind, id: string): Promise<void> {
  if (kind === "request") {
    unwrapVoid(
      await api.DELETE("/admin/requests/{request_id}", { params: { path: { request_id: id } } }),
    );
  } else {
    unwrapVoid(
      await api.DELETE("/admin/caregivers/{caregiver_id}", {
        params: { path: { caregiver_id: id } },
      }),
    );
  }
}

function save(name: string, type: string, content: string) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  // Safari starts the download after the click has returned.
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

interface PersonalDataProps {
  kind: Kind;
  id: string;
  /** Why the data cannot be erased now. */
  blocked?: string;
}

/** Copy and erasure of a person's data. Only the admin sees it, and only the admin can do it. */
export function PersonalDataCard(props: PersonalDataProps) {
  return useStaffUser()?.role === "admin" ? <PersonalData {...props} /> : null;
}

function PersonalData({ kind, id, blocked }: PersonalDataProps) {
  const router = useRouter();
  const wordId = useId();
  const [copy, setCopy] = useState<DataCopy | null>(null);
  const [pending, setPending] = useState<"copy" | "erase" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [eraseError, setEraseError] = useState<string | null>(null);
  const [word, setWord] = useState("");
  const text = TEXT[kind];

  async function prepare() {
    setPending("copy");
    setError(null);
    try {
      setCopy(await fetchCopy(kind, id));
    } catch (err: unknown) {
      setError(toApiError(err).message);
    } finally {
      setPending(null);
    }
  }

  async function handleErase(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (word.trim().toUpperCase() !== CONFIRM_WORD) return;
    setPending("erase");
    setEraseError(null);
    try {
      await erase(kind, id);
      toast.success("Dati cancellati.");
      router.replace(text.list);
    } catch (err: unknown) {
      setEraseError(toApiError(err).message);
      setPending(null);
    }
  }

  const day = copy?.generated_at.slice(0, 10);

  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <h2 className="text-lg font-semibold">Dati personali</h2>
        </CardTitle>
        <CardDescription className="text-sm">{text.intro}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4 text-sm">
        {copy ? (
          <div role="status" className="space-y-3">
            <p>La copia è pronta: il testo è per la persona, il file JSON per un altro servizio.</p>
            {copy.texts_to_read.length > 0 && (
              <div>
                <p className="font-bold">
                  Prima di consegnarla rileggi questi testi: possono nominare altre persone.
                </p>
                <ul className="list-disc pl-5">
                  {copy.texts_to_read.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
            )}
            {copy.files.length > 0 && (
              <div>
                <p className="font-bold">Fanno parte della copia anche questi documenti:</p>
                <ul className="list-disc pl-5">
                  {copy.files.map((file) => (
                    <li key={file.path}>
                      <a
                        href={`${API_BASE_URL}${file.path}`}
                        target="_blank"
                        rel="noopener"
                        className="font-bold text-brand underline underline-offset-4"
                      >
                        {file.label}
                        <span className="sr-only">, in una nuova scheda</span>
                      </a>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {copy.other_request_ids.length > 0 && (
              <div>
                <p className="font-bold">
                  Con la stessa email ci sono altre richieste, da copiare o cancellare a parte:
                </p>
                <ul className="list-disc pl-5">
                  {copy.other_request_ids.map((other, index) => (
                    <li key={other}>
                      <Link
                        href={`/operatore/richieste/${other}`}
                        className="font-bold text-brand underline underline-offset-4"
                      >
                        Altra richiesta {index + 1}
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            <div className="flex flex-wrap gap-3">
              <Button
                type="button"
                variant="outline"
                className="h-10 px-4"
                onClick={() =>
                  save(`${text.file}-${day}.txt`, "text/plain;charset=utf-8", copy.summary)
                }
              >
                Scarica il testo
              </Button>
              <Button
                type="button"
                variant="outline"
                className="h-10 px-4"
                onClick={() =>
                  save(
                    `${text.file}-${day}.json`,
                    "application/json",
                    JSON.stringify({ generated_at: copy.generated_at, data: copy.data }, null, 2),
                  )
                }
              >
                Scarica il JSON
              </Button>
            </div>
          </div>
        ) : (
          <Button
            type="button"
            variant="outline"
            className="h-10 px-4"
            disabled={pending !== null}
            onClick={() => void prepare()}
          >
            {pending === "copy" ? "Preparazione in corso..." : "Prepara una copia dei dati"}
          </Button>
        )}

        <p>
          <Link
            href={`/admin/accessi?dati=${id}`}
            className="font-bold text-brand underline underline-offset-4"
          >
            Chi ha visto questi dati
          </Link>
        </p>

        {blocked ? (
          <p className="text-muted-foreground">{blocked}</p>
        ) : (
          <Dialog
            onOpenChange={() => {
              setWord("");
              setEraseError(null);
            }}
          >
            <DialogTrigger asChild>
              <Button type="button" variant="destructive" className="h-10 px-4">
                Cancella i dati
              </Button>
            </DialogTrigger>
            <DialogContent>
              <DialogHeader>
                <DialogTitle>Cancellare i dati?</DialogTitle>
                <DialogDescription>
                  {text.erase} Non si può tornare indietro. Nelle copie di sicurezza i dati restano
                  fino alla loro scadenza.
                </DialogDescription>
              </DialogHeader>
              <form onSubmit={handleErase} className="space-y-4">
                <div className="flex flex-col gap-1.5">
                  <Label htmlFor={wordId}>Scrivi {CONFIRM_WORD} per confermare</Label>
                  <Input
                    id={wordId}
                    value={word}
                    autoComplete="off"
                    onChange={(e) => setWord(e.target.value)}
                  />
                </div>
                {eraseError && (
                  <p role="alert" className="text-sm text-destructive">
                    {eraseError}
                  </p>
                )}
                <DialogFooter>
                  <DialogClose asChild>
                    <Button type="button" variant="outline" className="h-10 px-4">
                      Indietro
                    </Button>
                  </DialogClose>
                  <Button
                    type="submit"
                    variant="destructive"
                    className="h-10 px-4"
                    disabled={word.trim().toUpperCase() !== CONFIRM_WORD || pending !== null}
                  >
                    {pending === "erase" ? "Cancellazione in corso..." : "Cancella per sempre"}
                  </Button>
                </DialogFooter>
              </form>
            </DialogContent>
          </Dialog>
        )}
        {error && (
          <p role="alert" className="text-destructive">
            {error}
          </p>
        )}
      </CardContent>
    </Card>
  );
}

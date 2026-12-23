"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useId, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, unwrap, useApiMutation, type components } from "@/lib/api/client";
import { requestStatusLabel } from "@/lib/labels";

import {
  formatDateIt,
  shortRequestCode,
  type CareRequestOut,
  type CareRequestSummary,
} from "./labels";

type ReplacementType = components["schemas"]["ReplacementType"];
type ReplacementIn = components["schemas"]["ReplacementIn"];

const OPEN = ["submitted", "in_review", "matching", "proposed", "outcome_sent"];
const LINK = "font-medium text-primary underline underline-offset-4";

/** The request it replaces, the ones that replace it, and the form for a new one. */
export function ReplacementCard({ request }: { request: CareRequestOut }) {
  const replacements = request.replacements ?? [];
  const looking = replacements.some((item) => OPEN.includes(item.status));
  if (!request.can_be_replaced && !request.replacement_type && !replacements.length) return null;

  return (
    <Card className="mt-6">
      <CardHeader>
        <CardTitle>
          <h2 className="text-lg font-semibold">Sostituzione della badante</h2>
        </CardTitle>
        {request.can_be_replaced && !looking && (
          <CardDescription className="text-sm">
            Nasce una nuova richiesta con gli stessi bisogni. Questa resta com&apos;è, con la sua
            storia.
          </CardDescription>
        )}
      </CardHeader>
      <CardContent className="space-y-5 text-sm">
        {request.replacement_type && (
          <p>
            {request.replacement_type === "temporary"
              ? "Questa richiesta cerca una sostituta per un periodo. Il giorno dopo la fine il rapporto si chiude da solo."
              : "Questa richiesta cerca una nuova badante al posto della precedente."}{" "}
            {request.replaces_request_id && (
              <Link href={`/operatore/richieste/${request.replaces_request_id}`} className={LINK}>
                Apri la prima richiesta
              </Link>
            )}
          </p>
        )}
        {replacements.length > 0 && (
          <ul aria-label="Sostituzioni" className="space-y-2">
            {replacements.map((item) => (
              <li key={item.id}>
                <Link href={`/operatore/richieste/${item.id}`} className={LINK}>
                  Richiesta #{shortRequestCode(item.id)}
                </Link>
                {`: ${item.type === "temporary" ? "per un periodo" : "definitiva"}, dal ${formatDateIt(item.start)}`}
                {item.end && ` al ${formatDateIt(item.end)}`}
                {`. ${requestStatusLabel[item.status]}.`}
              </li>
            ))}
          </ul>
        )}
        {request.can_be_replaced && !looking && <ReplacementForm request={request} />}
      </CardContent>
    </Card>
  );
}

function ReplacementForm({ request }: { request: CareRequestOut }) {
  const id = useId();
  const router = useRouter();
  const active = request.status === "placed";
  const [type, setType] = useState<ReplacementType>(active ? "temporary" : "permanent");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const create = useApiMutation<ReplacementIn, CareRequestSummary>(async (body) =>
    unwrap(
      await api.POST("/requests/{request_id}/replacement", {
        params: { path: { request_id: request.id } },
        body,
      }),
    ),
  );

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      const created = await create.mutate({ type, period: { start, end: end || null } });
      router.push(`/operatore/richieste/${created.id}`);
    } catch {
      // Shown from create.error.
    }
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col items-start gap-4">
      {active && (
        <fieldset disabled={create.isPending} className="space-y-1">
          <legend className="mb-1 font-medium">Per quanto tempo?</legend>
          {(
            [
              ["temporary", "Per un periodo, poi la badante di adesso torna"],
              ["permanent", "Per sempre: la badante di adesso smette"],
            ] as const
          ).map(([value, label]) => (
            <label key={value} className="flex cursor-pointer items-center gap-3 py-1.5">
              <input
                type="radio"
                name={`${id}-type`}
                className="size-5 accent-brand"
                checked={type === value}
                onChange={() => setType(value)}
              />
              {label}
            </label>
          ))}
        </fieldset>
      )}
      <div className="flex flex-wrap gap-4">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`${id}-start`}>Dal</Label>
          <Input
            id={`${id}-start`}
            type="date"
            required
            className="h-10 bg-background"
            value={start}
            disabled={create.isPending}
            onChange={(event) => setStart(event.target.value)}
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`${id}-end`}>
            {type === "temporary" ? "Al" : "Al (vuoto se non c'è una fine)"}
          </Label>
          <Input
            id={`${id}-end`}
            type="date"
            required={type === "temporary"}
            min={start || undefined}
            className="h-10 bg-background"
            value={end}
            disabled={create.isPending}
            onChange={(event) => setEnd(event.target.value)}
          />
        </div>
      </div>
      <p className="text-muted-foreground">
        Concorda le date con la famiglia. Se il consenso è di più di un anno fa, o è stato ritirato,
        ti chiederemo di confermarlo di nuovo.
        {active &&
          type === "permanent" &&
          " Quando la badante di adesso finisce, registralo nella sua proposta con «Rapporto concluso»."}
      </p>
      {create.error && (
        <p role="alert" className="text-destructive">
          {create.error.message}
        </p>
      )}
      <Button type="submit" className="h-10 px-4" disabled={create.isPending}>
        {create.isPending ? "Un momento…" : "Trova una sostituta"}
      </Button>
    </form>
  );
}

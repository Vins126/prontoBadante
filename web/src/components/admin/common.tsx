import { Button } from "@/components/ui/button";
import type { UseApiResult } from "@/lib/api/client";

export function LoadState({ error, refetch }: Pick<UseApiResult<unknown>, "error" | "refetch">) {
  if (!error) return <p role="status">Caricamento…</p>;
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3">
      {error.message}
      <Button variant="outline" onClick={refetch}>
        Riprova
      </Button>
    </div>
  );
}

export const usd = new Intl.NumberFormat("it-IT", {
  style: "currency",
  currency: "USD",
  maximumFractionDigits: 6,
});

export const dateTime = new Intl.DateTimeFormat("it-IT", {
  dateStyle: "short",
  timeStyle: "medium",
  timeZone: "Europe/Rome",
});

import { buildRequestHighlights, type CareRequestOut } from "@/components/requests/labels";
import { Card, CardContent } from "@/components/ui/card";
import { api, unwrap, useApi } from "@/lib/api/client";

/** What the family asked for, next to the proposals. Opening a request writes an audit row. */
export function RequestRecap({ requestId }: { requestId: string }) {
  const { data, error } = useApi<CareRequestOut>(
    async (signal) =>
      unwrap(
        await api.GET("/requests/{request_id}", {
          params: { path: { request_id: requestId } },
          signal,
          cache: "no-store",
        }),
      ),
    [requestId],
  );
  return (
    <Card className="text-base">
      <CardContent className="flex flex-col gap-2 py-1">
        <h2 className="text-lg font-bold">Cosa chiede la famiglia</h2>
        {data ? (
          <ul className="flex flex-col gap-1 leading-relaxed wrap-anywhere">
            {buildRequestHighlights(data).map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        ) : (
          <p className="text-muted-foreground">
            {error
              ? "Non riesco a caricare il riepilogo. Lo trovi nella pagina della richiesta."
              : "Caricamento del riepilogo…"}
          </p>
        )}
      </CardContent>
    </Card>
  );
}

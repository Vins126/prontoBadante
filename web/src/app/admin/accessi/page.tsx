import type { Metadata } from "next";

import { AuditTrail } from "@/components/admin/audit-trail";
import { BackLink } from "@/components/staff/back-link";

export const instant = false;

export const metadata: Metadata = { title: "Registro degli accessi | prontoBadante" };

export default async function Page({ searchParams }: PageProps<"/admin/accessi">) {
  // `dati`: the id of a request or of a caregiver, never a name.
  const { dati } = await searchParams;
  const about = typeof dati === "string" && /^[0-9a-f-]{36}$/.test(dati) ? dati : null;
  return (
    <main className="mx-auto w-full max-w-6xl space-y-6 px-4 py-8 sm:px-6">
      <BackLink href="/admin">Torna all&apos;amministrazione</BackLink>
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Registro degli accessi</h1>
        <p className="text-muted-foreground">Chi ha visto o cambiato qualcosa, e quando.</p>
      </div>
      <AuditTrail key={about} about={about} />
    </main>
  );
}

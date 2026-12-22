import type { Metadata } from "next";

import { Users } from "@/components/admin/users";
import { BackLink } from "@/components/staff/back-link";

export const metadata: Metadata = { title: "Account | prontoBadante" };

export default function Page() {
  return (
    <main className="mx-auto w-full max-w-6xl space-y-6 px-4 py-8 sm:px-6">
      <BackLink href="/admin">Torna all&apos;amministrazione</BackLink>
      <h1 className="text-2xl font-bold tracking-tight">Account di operatori e amministratori</h1>
      <Users />
    </main>
  );
}

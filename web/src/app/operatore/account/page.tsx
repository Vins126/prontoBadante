import type { Metadata } from "next";

import { BackLink } from "@/components/staff/back-link";
import { EmailNotices } from "@/components/staff/email-notices";
import { RememberedDevices } from "@/components/staff/remembered-devices";

export const metadata: Metadata = { title: "Il tuo account | prontoBadante" };

export default function Page() {
  return (
    <main className="mx-auto w-full max-w-6xl space-y-6 px-4 py-8 sm:px-6">
      <BackLink href="/operatore">Torna alle richieste</BackLink>
      <h1 className="text-2xl font-bold tracking-tight">Il tuo account</h1>
      <RememberedDevices />
      <EmailNotices />
    </main>
  );
}

import type { Metadata } from "next";

import { RequestDetail } from "@/components/requests/request-detail";

// StaffShell (in operatore/layout.tsx) calls usePathname(), and this route displays
// live authenticated request data, so opt out of static prerendering under cacheComponents.
export const instant = false;

export const metadata: Metadata = {
  title: "Dettaglio richiesta | prontoBadante",
};

export default async function OperatoreRequestDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <RequestDetail requestId={id} />;
}

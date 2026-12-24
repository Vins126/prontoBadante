import type { Metadata } from "next";

import { PhoneDraftPage } from "@/components/requests/phone-draft-page";

// As in richieste/[id]: live data of a signed-in operator, never prerendered.
export const instant = false;

export const metadata: Metadata = {
  title: "Telefonata da completare | prontoBadante",
};

export default async function OperatorePhoneDraftPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <PhoneDraftPage draftId={id} />;
}

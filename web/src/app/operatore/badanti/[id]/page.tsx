import type { Metadata } from "next";

import { CaregiverDetail } from "@/components/caregiver-review/caregiver-detail";

export const instant = false;

export const metadata: Metadata = { title: "Profilo badante | prontoBadante" };

export default async function BadantePage({ params }: PageProps<"/operatore/badanti/[id]">) {
  const { id } = await params;
  return <CaregiverDetail key={id} id={id} />;
}

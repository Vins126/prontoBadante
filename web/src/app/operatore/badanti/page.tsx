import type { Metadata } from "next";

import { CaregiverList } from "@/components/caregiver-review/caregiver-list";

// StaffShell waits for the authenticated user before rendering the list.
export const instant = false;

export const metadata: Metadata = { title: "Badanti | prontoBadante" };

export default function BadantiPage() {
  return <CaregiverList />;
}

import type { ReactNode } from "react";

import { StaffShell } from "@/components/staff/staff-shell";

export default function OperatoreLayout({ children }: { children: ReactNode }) {
  return <StaffShell requiredRole="staff">{children}</StaffShell>;
}

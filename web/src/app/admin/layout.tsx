import type { ReactNode } from "react";

import { StaffShell } from "@/components/staff/staff-shell";

export default function AdminLayout({ children }: { children: ReactNode }) {
  return <StaffShell requiredRole="admin">{children}</StaffShell>;
}

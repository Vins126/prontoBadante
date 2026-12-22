import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

import { statusLabel, type Status } from "./labels";

const STATUS_CLASSES: Record<Status, string> = {
  candidate: "border-amber-300 bg-amber-50 text-amber-950",
  active: "border-emerald-300 bg-emerald-50 text-emerald-950",
  busy: "border-sky-300 bg-sky-50 text-sky-950",
  suspended: "border-stone-300 bg-stone-100 text-stone-700",
  rejected: "border-red-300 bg-red-50 text-red-950",
};

/** The state of a caregiver, in the same colour wherever staff see it. */
export function StatusBadge({ status }: { status: Status }) {
  return (
    <Badge variant="outline" className={cn("h-7 px-2.5 text-base", STATUS_CLASSES[status])}>
      {statusLabel[status]}
    </Badge>
  );
}

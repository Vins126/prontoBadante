import type { ReactNode } from "react";
import { Check } from "lucide-react";

interface ChoiceTileProps {
  type: "radio" | "checkbox";
  id: string;
  name: string;
  value?: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
  label: ReactNode;
  description?: string;
  /** Extra classes for the visible tile, such as a smaller text for two columns on a phone. */
  className?: string;
  required?: boolean;
  invalid?: boolean;
  describedBy?: string;
}

/** A radio button or checkbox as a large tile: the whole tile can be tapped. */
export function ChoiceTile({
  type,
  id,
  name,
  value,
  checked,
  onChange,
  label,
  description,
  className = "text-lg",
  required,
  invalid,
  describedBy,
}: ChoiceTileProps) {
  return (
    <div className="relative grid grid-cols-1">
      <input
        id={id}
        type={type}
        name={name}
        value={value}
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        required={required}
        aria-invalid={invalid}
        aria-describedby={describedBy}
        className="peer sr-only"
      />
      <label
        htmlFor={id}
        className={`flex min-h-14 cursor-pointer items-center gap-2 rounded-xl border-2 px-2.5 py-2 leading-snug text-foreground transition-colors peer-focus-visible:outline-3 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-brand motion-reduce:transition-none sm:gap-3 sm:px-4 ${
          checked ? "border-brand bg-accent font-bold" : "border-input bg-card hover:bg-muted/60"
        } ${className}`}
      >
        <span
          aria-hidden="true"
          className={`flex size-6 shrink-0 items-center justify-center border-2 ${
            type === "radio" ? "rounded-full" : "rounded"
          } ${checked ? "border-brand bg-brand text-white" : "border-input bg-white"}`}
        >
          {checked && <Check className="size-4" />}
        </span>
        <span className="min-w-0 hyphens-auto break-words">
          {label}
          {description && (
            <span className="block text-base font-normal text-muted-foreground">{description}</span>
          )}
        </span>
      </label>
    </div>
  );
}

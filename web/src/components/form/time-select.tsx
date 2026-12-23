import { Label } from "@/components/ui/label";
import { useTranslator } from "@/lib/i18n/context";

import { timeOptions } from "./schedule-times";

interface TimeSelectProps {
  id: string;
  name: string;
  label: string;
  value: string;
  error?: string;
  onChange: (value: string) => void;
}

/** A native list instead of a time input: always shows its real value, no typing needed. */
export function TimeSelect({ id, name, label, value, error, onChange }: TimeSelectProps) {
  const { message } = useTranslator();
  const errorId = `${id}-error`;
  return (
    <div className="flex flex-col gap-2">
      <Label htmlFor={id} className="text-lg font-bold text-foreground">
        {label}
      </Label>
      <select
        id={id}
        name={name}
        required
        value={value}
        onChange={(e) => onChange(e.target.value)}
        aria-invalid={error ? "true" : "false"}
        aria-describedby={error ? errorId : undefined}
        className="min-h-14 w-full rounded-lg border border-input bg-background px-4 text-xl font-bold text-foreground outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 aria-invalid:border-destructive"
      >
        {timeOptions(value).map((time) => (
          <option key={time} value={time}>
            {time}
          </option>
        ))}
      </select>
      {error && (
        <p id={errorId} role="alert" className="text-base font-medium text-red-800">
          {message(error)}
        </p>
      )}
    </div>
  );
}

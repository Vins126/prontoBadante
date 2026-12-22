import { useState, type ReactNode } from "react";
import { ChevronDown, Plus, Trash2 } from "lucide-react";

import { ChoiceTile } from "@/components/form/choice-tile";
import { describeTimes } from "@/components/form/schedule-times";
import { TimeSelect } from "@/components/form/time-select";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

import { MAX_WEEKS, type AvailabilityDraft, type ValidationErrors } from "./form-state";
import {
  AVAILABILITY_TYPE_LABELS,
  AVAILABILITY_TYPE_OPTIONS,
  WEEKDAY_OPTIONS,
  formatDateIt,
} from "./labels";

const EVERY_DAY = [1, 2, 3, 4, 5, 6, 7];
const WORKING_DAYS = [1, 2, 3, 4, 5];

/** The whole choice in one sentence, or what is still missing. */
export function describeAvailability(item: AvailabilityDraft): string {
  if (!item.type) return "Scegli quando puoi lavorare.";
  if (item.weekdays.length === 0) return "Scegli almeno un giorno.";
  const days =
    item.weekdays.length === 7
      ? "tutti i giorni"
      : WEEKDAY_OPTIONS.filter((day) => item.weekdays.includes(day.value))
          .map((day) => day.full.toLowerCase())
          .join(", ");
  // "night" only allows an end on the next morning, which the API accepts for every type.
  const times =
    item.type === "live_in" ? null : describeTimes("night", item.start_time, item.end_time);
  return [
    `${AVAILABILITY_TYPE_LABELS[item.type]}, ${days}.`,
    times,
    item.start && `Dal ${formatDateIt(item.start)}.`,
  ]
    .filter(Boolean)
    .join(" ");
}

interface AvailabilityStepProps {
  availabilities: AvailabilityDraft[];
  errors: ValidationErrors;
  onChange: (index: number, patch: Partial<AvailabilityDraft>) => void;
  onAdd: () => void;
  onRemove: (index: number) => void;
}

export function AvailabilityStep({
  availabilities,
  errors,
  onChange,
  onAdd,
  onRemove,
}: AvailabilityStepProps) {
  return (
    <div className="flex flex-col gap-6">
      {errors.availabilities && <ErrorText>{errors.availabilities}</ErrorText>}
      {availabilities.map((item, index) => (
        <AvailabilityFields
          key={item.id}
          item={item}
          index={index}
          isOnlyOne={availabilities.length === 1}
          errors={errors}
          onChange={(patch) => onChange(index, patch)}
          onRemove={() => onRemove(index)}
        />
      ))}
      <Button
        type="button"
        variant="outline"
        onClick={onAdd}
        className="h-auto min-h-12 w-fit px-4 text-base whitespace-normal"
      >
        <Plus className="size-5" aria-hidden="true" />
        Aggiungi altri giorni o orari
      </Button>
    </div>
  );
}

function AvailabilityFields({
  item,
  index,
  isOnlyOne,
  errors,
  onChange,
  onRemove,
}: {
  item: AvailabilityDraft;
  index: number;
  isOnlyOne: boolean;
  errors: ValidationErrors;
  onChange: (patch: Partial<AvailabilityDraft>) => void;
  onRemove: () => void;
}) {
  const id = `avail-${index}`;
  const error = (field: string) => errors[`availabilities.${index}.${field}`];
  const daysError = error("schedule.weekdays");
  const hasOptionalError = Boolean(error("period.end") || error("min_weeks") || error("max_weeks"));
  const [showsOptional, setShowsOptional] = useState(
    Boolean(item.end || item.min_weeks || item.max_weeks),
  );
  // A wrong answer is never hidden.
  const isOptionalOpen = showsOptional || hasOptionalError;

  return (
    <fieldset
      className={isOnlyOne ? "flex flex-col gap-5" : "flex flex-col gap-5 rounded-xl border p-3"}
    >
      <legend className={isOnlyOne ? "sr-only" : "px-1 text-lg font-bold"}>
        Disponibilità {index + 1}
      </legend>
      {!isOnlyOne && (
        <Button
          type="button"
          variant="destructive"
          onClick={onRemove}
          aria-label={`Rimuovi disponibilità ${index + 1}`}
          className="min-h-11 self-end px-3 text-base"
        >
          <Trash2 className="size-5" aria-hidden="true" />
          Rimuovi
        </Button>
      )}

      <Group legend="Tipo di presenza" error={error("type")} errorId={`${id}-type-error`}>
        <div className="grid grid-cols-2 gap-2">
          {AVAILABILITY_TYPE_OPTIONS.map((option) => (
            <ChoiceTile
              key={option.value}
              type="radio"
              id={`${id}-type-${option.value}`}
              name={`availabilities.${index}.type`}
              value={option.value}
              checked={item.type === option.value}
              onChange={() => onChange({ type: option.value })}
              label={option.label}
            />
          ))}
        </div>
      </Group>

      <Group legend="In quali giorni" error={daysError} errorId={`${id}-days-error`}>
        <div className="grid grid-cols-4 gap-1.5 min-[380px]:grid-cols-7">
          {WEEKDAY_OPTIONS.map((day) => {
            const checked = item.weekdays.includes(day.value);
            return (
              <div key={day.value} className="relative grid">
                <input
                  id={`${id}-day-${day.value}`}
                  name={`availabilities.${index}.weekdays`}
                  type="checkbox"
                  aria-label={day.full}
                  aria-invalid={daysError ? "true" : "false"}
                  checked={checked}
                  onChange={() =>
                    onChange({
                      weekdays: checked
                        ? item.weekdays.filter((other) => other !== day.value)
                        : [...item.weekdays, day.value].sort((a, b) => a - b),
                    })
                  }
                  className="peer sr-only"
                />
                <label
                  htmlFor={`${id}-day-${day.value}`}
                  className={`flex min-h-12 cursor-pointer items-center justify-center rounded-lg border-2 text-base font-bold peer-focus-visible:outline-3 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-brand ${
                    checked
                      ? "border-brand bg-brand text-white"
                      : "border-input bg-card text-foreground hover:bg-muted/60"
                  }`}
                >
                  {day.short}
                </label>
              </div>
            );
          })}
        </div>
        <div className="flex flex-wrap gap-2">
          {[
            { label: "Da lunedì a venerdì", weekdays: WORKING_DAYS },
            { label: "Tutti i giorni", weekdays: EVERY_DAY },
          ].map((choice) => (
            <Button
              key={choice.label}
              type="button"
              variant="secondary"
              onClick={() => onChange({ weekdays: choice.weekdays })}
              className="min-h-11 px-3 text-base"
            >
              {choice.label}
            </Button>
          ))}
        </div>
      </Group>

      {item.type !== "" && item.type !== "live_in" && (
        <div className="grid grid-cols-2 items-start gap-3">
          <TimeSelect
            id={`${id}-start_time`}
            name={`availabilities.${index}.start_time`}
            label="Orario di inizio"
            value={item.start_time}
            error={error("schedule.start_time")}
            onChange={(start_time) => onChange({ start_time })}
          />
          <TimeSelect
            id={`${id}-end_time`}
            name={`availabilities.${index}.end_time`}
            label="Orario di fine"
            value={item.end_time}
            error={error("schedule.end_time")}
            onChange={(end_time) => onChange({ end_time })}
          />
        </div>
      )}

      <Field
        id={`${id}-start`}
        name={`availabilities.${index}.period.start`}
        label="Disponibile dal"
        type="date"
        required
        value={item.start}
        error={error("period.start")}
        onChange={(start) => onChange({ start })}
      />

      <p aria-live="polite" className="rounded-xl bg-accent px-4 py-3 text-lg font-bold">
        {describeAvailability(item)}
      </p>

      <div className="flex flex-col gap-4">
        <Button
          type="button"
          variant="link"
          aria-expanded={isOptionalOpen}
          aria-controls={`${id}-optional`}
          onClick={() => setShowsOptional(!isOptionalOpen)}
          className="h-auto min-h-11 self-start px-0 text-left text-base whitespace-normal underline"
        >
          <ChevronDown
            className={`size-5 ${isOptionalOpen ? "rotate-180" : ""}`}
            aria-hidden="true"
          />
          Data di fine e durata (facoltativo)
        </Button>
        <div id={`${id}-optional`} hidden={!isOptionalOpen}>
          <div className="grid gap-4 sm:grid-cols-3 sm:items-end">
            <Field
              id={`${id}-end`}
              name={`availabilities.${index}.period.end`}
              label="Fino al"
              type="date"
              min={item.start}
              value={item.end}
              error={error("period.end")}
              onChange={(end) => onChange({ end })}
            />
            <Field
              id={`${id}-min_weeks`}
              name={`availabilities.${index}.min_weeks`}
              label="Durata minima in settimane"
              type="text"
              inputMode="numeric"
              placeholder={`1–${MAX_WEEKS}`}
              value={item.min_weeks}
              error={error("min_weeks")}
              onChange={(min_weeks) => onChange({ min_weeks })}
            />
            <Field
              id={`${id}-max_weeks`}
              name={`availabilities.${index}.max_weeks`}
              label="Durata massima in settimane"
              type="text"
              inputMode="numeric"
              placeholder={`1–${MAX_WEEKS}`}
              value={item.max_weeks}
              error={error("max_weeks")}
              onChange={(max_weeks) => onChange({ max_weeks })}
            />
          </div>
        </div>
      </div>
    </fieldset>
  );
}

function ErrorText({ id, children }: { id?: string; children: ReactNode }) {
  return (
    <p id={id} className="text-base font-medium text-destructive">
      {children}
    </p>
  );
}

function Group({
  legend,
  error,
  errorId,
  children,
}: {
  legend: string;
  error?: string;
  errorId: string;
  children: ReactNode;
}) {
  return (
    <fieldset aria-describedby={error ? errorId : undefined} className="flex flex-col gap-2">
      <legend className="mb-2 text-lg font-bold">{legend}</legend>
      {children}
      {error && <ErrorText id={errorId}>{error}</ErrorText>}
    </fieldset>
  );
}

function Field({
  id,
  label,
  error,
  onChange,
  ...input
}: Omit<React.ComponentProps<typeof Input>, "id" | "onChange"> & {
  id: string;
  label: string;
  error?: string;
  onChange: (value: string) => void;
}) {
  return (
    <div className="flex flex-col gap-2">
      <Label htmlFor={id} className="text-lg font-bold">
        {label}
      </Label>
      <Input
        {...input}
        id={id}
        onChange={(e) => onChange(e.target.value)}
        aria-invalid={error ? "true" : "false"}
        aria-describedby={error ? `${id}-error` : undefined}
        className="min-h-14 px-4 text-lg"
      />
      {error && <ErrorText id={`${id}-error`}>{error}</ErrorText>}
    </div>
  );
}

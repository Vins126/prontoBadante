"use client";

import { useId, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  availabilityTypeLabel,
  type AvailabilityType,
  type CareRequestOut,
} from "@/components/requests/labels";
import type { components } from "@/lib/api/schema";

export type CareRequestTerms = components["schemas"]["CareRequestTermsIn"];

const WEEKDAYS = ["Lunedì", "Martedì", "Mercoledì", "Giovedì", "Venerdì", "Sabato", "Domenica"];
const FIELD = "h-10 bg-background";

export interface RequestTermsFormProps {
  request: CareRequestOut;
  pending: boolean;
  onSubmit: (terms: CareRequestTerms) => void;
}

/** The parts of a request the family can agree to change. Care needs are not among them. */
export function RequestTermsForm({ request, pending, onSubmit }: RequestTermsFormProps) {
  const id = useId();
  const [careType, setCareType] = useState<AvailabilityType>(request.care_type);
  const [weekdays, setWeekdays] = useState<number[]>(request.schedule.weekdays);
  const [startTime, setStartTime] = useState(request.schedule.start_time?.slice(0, 5) ?? "");
  const [endTime, setEndTime] = useState(request.schedule.end_time?.slice(0, 5) ?? "");
  const [start, setStart] = useState(request.period.start);
  const [end, setEnd] = useState(request.period.end ?? "");
  const [privateRoom, setPrivateRoom] = useState(request.private_room_available ?? false);
  const [needsDriver, setNeedsDriver] = useState(request.needs_driver);
  const [pets, setPets] = useState(request.care_recipient.pets_at_home ?? false);
  const [smokingOk, setSmokingOk] = useState(request.care_recipient.smoking_ok ?? false);
  const [error, setError] = useState<string | null>(null);
  const liveIn = careType === "live_in";

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const problem =
      weekdays.length === 0
        ? "Scegli almeno un giorno."
        : !liveIn && (!startTime || !endTime)
          ? "Indica l'orario di inizio e quello di fine."
          : !liveIn && startTime === endTime
            ? "L'orario di inizio e quello di fine devono essere diversi."
            : !liveIn && careType !== "night" && endTime < startTime
              ? "L'orario di fine deve essere dopo quello di inizio, tranne che per l'assistenza notturna."
              : !start
                ? "Indica la data di inizio."
                : end && end < start
                  ? "La data di fine non può essere precedente alla data di inizio."
                  : null;
    setError(problem);
    if (problem) return;
    onSubmit({
      care_type: careType,
      schedule: {
        weekdays: [...weekdays].sort((a, b) => a - b),
        start_time: liveIn ? null : startTime,
        end_time: liveIn ? null : endTime,
      },
      period: { start, end: end || null },
      private_room_available: liveIn ? privateRoom : null,
      needs_driver: needsDriver,
      pets_at_home: pets,
      smoking_ok: smokingOk,
    });
  }

  function checkbox(name: string, label: string, checked: boolean, set: (v: boolean) => void) {
    return (
      <div className="flex items-center gap-2">
        <input
          id={`${id}-${name}`}
          type="checkbox"
          className="size-4"
          checked={checked}
          onChange={(e) => set(e.target.checked)}
        />
        <Label htmlFor={`${id}-${name}`}>{label}</Label>
      </div>
    );
  }

  return (
    <form onSubmit={handleSubmit} noValidate aria-label="Modifica la richiesta">
      <fieldset disabled={pending} className="flex flex-col gap-5">
        <div className="flex flex-col gap-1.5 sm:max-w-xs">
          <Label htmlFor={`${id}-type`}>Tipo di assistenza</Label>
          <select
            id={`${id}-type`}
            value={careType}
            onChange={(e) => setCareType(e.target.value as AvailabilityType)}
            className="h-10 rounded-lg border border-input bg-background px-2.5 text-sm focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none"
          >
            {Object.entries(availabilityTypeLabel).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>

        <fieldset>
          <legend className="mb-2 text-sm font-medium">Giorni</legend>
          <div className="flex flex-wrap gap-x-5 gap-y-2">
            {WEEKDAYS.map((label, index) => {
              const day = index + 1;
              return (
                <div key={day}>
                  {checkbox(`day-${day}`, label, weekdays.includes(day), (on) =>
                    setWeekdays((prev) => (on ? [...prev, day] : prev.filter((d) => d !== day))),
                  )}
                </div>
              );
            })}
          </div>
        </fieldset>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {!liveIn ? (
            <>
              <div className="flex flex-col gap-1.5">
                <Label htmlFor={`${id}-from`}>Dalle ore</Label>
                <Input
                  id={`${id}-from`}
                  type="time"
                  className={FIELD}
                  value={startTime}
                  onChange={(e) => setStartTime(e.target.value)}
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <Label htmlFor={`${id}-to`}>Alle ore</Label>
                <Input
                  id={`${id}-to`}
                  type="time"
                  className={FIELD}
                  value={endTime}
                  onChange={(e) => setEndTime(e.target.value)}
                />
              </div>
            </>
          ) : null}
          <div className="flex flex-col gap-1.5">
            <Label htmlFor={`${id}-start`}>Data di inizio</Label>
            <Input
              id={`${id}-start`}
              type="date"
              className={FIELD}
              value={start}
              onChange={(e) => setStart(e.target.value)}
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor={`${id}-end`}>Data di fine (vuota se non c&apos;è)</Label>
            <Input
              id={`${id}-end`}
              type="date"
              className={FIELD}
              value={end}
              onChange={(e) => setEnd(e.target.value)}
            />
          </div>
        </div>

        <div className="flex flex-wrap gap-x-6 gap-y-2">
          {liveIn
            ? checkbox("room", "Stanza privata disponibile", privateRoom, setPrivateRoom)
            : null}
          {checkbox("driver", "Servono patente e auto", needsDriver, setNeedsDriver)}
          {checkbox("pets", "Animali in casa", pets, setPets)}
          {checkbox("smoking", "Va bene anche se fuma", smokingOk, setSmokingOk)}
        </div>

        {error ? (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        ) : null}

        <div>
          <Button type="submit" className="h-10 px-4">
            {pending ? "Salvataggio…" : "Salva e cerca di nuovo"}
          </Button>
        </div>
      </fieldset>
    </form>
  );
}

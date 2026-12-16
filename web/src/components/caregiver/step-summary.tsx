"use client";

import Link from "next/link";
import { CheckCircle2, Pencil } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

import type { CaregiverFormState } from "./form-state";
import {
  AVAILABILITY_TYPE_LABELS,
  DIET_LABELS,
  GENDER_LABELS,
  LANGUAGE_LEVEL_LABELS,
  QUALIFICATION_TYPE_LABELS,
  formatDateIt,
  formatTimeRange,
  formatWeekdays,
  languageLabel,
  type AvailabilityType,
  type CaregiverSummary,
  type Gender,
  type LanguageLevel,
  type QualificationType,
  type Skill,
  type SkillOut,
  type StepNumber,
} from "./labels";

export interface SummaryStepProps {
  state: CaregiverFormState;
  skillLabels: ReadonlyMap<Skill, SkillOut>;
  onEditStep: (step: StepNumber) => void;
}

export function SummaryStep({ state, skillLabels, onEditStep }: SummaryStepProps) {
  const selectedSkills = (
    Object.entries(state.skills) as Array<[Skill, { selected: boolean; years_experience: string }]>
  ).filter(([, draft]) => draft?.selected);

  return (
    <div className="flex flex-col gap-5">
      <section aria-labelledby="summary-personal" className="rounded-xl border border-border p-4">
        <div className="flex items-center justify-between gap-2 border-b border-border pb-3">
          <h3 id="summary-personal" className="text-lg font-bold">
            1. Dati personali
          </h3>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => onEditStep(1)}
            aria-label="Modifica dati personali"
            className="min-h-10 gap-1.5"
          >
            <Pencil className="size-3.5" aria-hidden="true" />
            Modifica
          </Button>
        </div>
        <dl className="mt-3 grid gap-2 text-base sm:grid-cols-2">
          <div>
            <dt className="text-sm text-muted-foreground">Nome e cognome</dt>
            <dd className="font-medium">
              {state.first_name.trim()} {state.last_name.trim()}
            </dd>
          </div>
          <div>
            <dt className="text-sm text-muted-foreground">Data di nascita</dt>
            <dd className="font-medium">
              {state.birth_date ? formatDateIt(state.birth_date) : "—"}
            </dd>
          </div>
          <div>
            <dt className="text-sm text-muted-foreground">Genere</dt>
            <dd className="font-medium">
              {state.gender ? GENDER_LABELS[state.gender as Gender] : "—"}
            </dd>
          </div>
          <div>
            <dt className="text-sm text-muted-foreground">Email</dt>
            <dd className="break-all font-medium">{state.email.trim()}</dd>
          </div>
          <div>
            <dt className="text-sm text-muted-foreground">Telefono</dt>
            <dd className="font-medium">{state.phone.trim()}</dd>
          </div>
          <div>
            <dt className="text-sm text-muted-foreground">Password</dt>
            <dd className="font-medium">Impostata (nascosta per sicurezza)</dd>
          </div>
        </dl>
      </section>

      <section aria-labelledby="summary-location" className="rounded-xl border border-border p-4">
        <div className="flex items-center justify-between gap-2 border-b border-border pb-3">
          <h3 id="summary-location" className="text-lg font-bold">
            2. Zona e spostamenti
          </h3>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => onEditStep(2)}
            aria-label="Modifica zona e spostamenti"
            className="min-h-10 gap-1.5"
          >
            <Pencil className="size-3.5" aria-hidden="true" />
            Modifica
          </Button>
        </div>
        <dl className="mt-3 grid gap-2 text-base sm:grid-cols-2">
          <div>
            <dt className="text-sm text-muted-foreground">Comune</dt>
            <dd className="font-medium">
              {state.municipality
                ? `${state.municipality.name} (${state.municipality.province}) — CAP ${state.municipality.cap}`
                : state.municipality_code}
            </dd>
          </div>
          <div>
            <dt className="text-sm text-muted-foreground">Raggio di spostamento</dt>
            <dd className="font-medium">Fino a {state.max_distance_km.trim()} km</dd>
          </div>
          <div>
            <dt className="text-sm text-muted-foreground">Patente di guida</dt>
            <dd className="font-medium">{state.has_driving_license ? "Sì" : "No"}</dd>
          </div>
          <div>
            <dt className="text-sm text-muted-foreground">Auto propria</dt>
            <dd className="font-medium">{state.has_car ? "Sì" : "No"}</dd>
          </div>
        </dl>
      </section>

      <section aria-labelledby="summary-languages" className="rounded-xl border border-border p-4">
        <div className="flex items-center justify-between gap-2 border-b border-border pb-3">
          <h3 id="summary-languages" className="text-lg font-bold">
            3. Lingue
          </h3>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => onEditStep(3)}
            aria-label="Modifica lingue"
            className="min-h-10 gap-1.5"
          >
            <Pencil className="size-3.5" aria-hidden="true" />
            Modifica
          </Button>
        </div>
        <ul className="mt-3 flex flex-wrap gap-2">
          {state.languages.map((item) => (
            <li key={item.id}>
              <Badge variant="secondary" className="px-3 py-1 text-sm">
                {languageLabel(item.language)} —{" "}
                {item.level ? LANGUAGE_LEVEL_LABELS[item.level as LanguageLevel] : "—"}
              </Badge>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="summary-skills" className="rounded-xl border border-border p-4">
        <div className="flex items-center justify-between gap-2 border-b border-border pb-3">
          <h3 id="summary-skills" className="text-lg font-bold">
            4. Competenze
          </h3>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => onEditStep(4)}
            aria-label="Modifica competenze"
            className="min-h-10 gap-1.5"
          >
            <Pencil className="size-3.5" aria-hidden="true" />
            Modifica
          </Button>
        </div>
        {selectedSkills.length === 0 ? (
          <p className="mt-3 text-base text-muted-foreground">Nessuna competenza selezionata.</p>
        ) : (
          <ul className="mt-3 flex flex-col gap-1.5 text-base">
            {selectedSkills.map(([code, draft]) => {
              const years = Number(draft.years_experience.trim());
              const yearsText = years === 1 ? "1 anno" : `${years} anni`;
              return (
                <li key={code} className="flex items-baseline justify-between gap-2">
                  <span>{skillLabels.get(code)?.label_it ?? code}</span>
                  <span className="text-sm font-medium text-muted-foreground">{yearsText}</span>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      <section
        aria-labelledby="summary-qualifications"
        className="rounded-xl border border-border p-4"
      >
        <div className="flex items-center justify-between gap-2 border-b border-border pb-3">
          <h3 id="summary-qualifications" className="text-lg font-bold">
            5. Qualifiche
          </h3>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => onEditStep(5)}
            aria-label="Modifica qualifiche"
            className="min-h-10 gap-1.5"
          >
            <Pencil className="size-3.5" aria-hidden="true" />
            Modifica
          </Button>
        </div>
        {state.qualifications.length === 0 ? (
          <p className="mt-3 text-base text-muted-foreground">Nessuna qualifica inserita.</p>
        ) : (
          <ul className="mt-3 flex flex-col gap-3 text-base">
            {state.qualifications.map((item) => (
              <li key={item.id} className="rounded-lg bg-muted/40 p-3">
                <p className="font-medium">
                  {item.type ? QUALIFICATION_TYPE_LABELS[item.type as QualificationType] : "—"}
                  {item.title.trim() ? ` — ${item.title.trim()}` : ""}
                </p>
                <p className="text-sm text-muted-foreground">
                  Ente: {item.issuer.trim()} · Rilasciata il {formatDateIt(item.issued_on)}
                  {item.expires_on.trim()
                    ? ` · Scadenza: ${formatDateIt(item.expires_on)}`
                    : " · Nessuna scadenza"}
                </p>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section
        aria-labelledby="summary-availabilities"
        className="rounded-xl border border-border p-4"
      >
        <div className="flex items-center justify-between gap-2 border-b border-border pb-3">
          <h3 id="summary-availabilities" className="text-lg font-bold">
            6. Disponibilità
          </h3>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => onEditStep(6)}
            aria-label="Modifica disponibilità"
            className="min-h-10 gap-1.5"
          >
            <Pencil className="size-3.5" aria-hidden="true" />
            Modifica
          </Button>
        </div>
        <ul className="mt-3 flex flex-col gap-3 text-base">
          {state.availabilities.map((item) => {
            const type = item.type as AvailabilityType;
            return (
              <li key={item.id} className="rounded-lg bg-muted/40 p-3">
                <p className="font-medium">
                  {AVAILABILITY_TYPE_LABELS[type]} — {formatWeekdays(item.weekdays)}
                </p>
                <p className="text-sm text-muted-foreground">
                  Orario: {formatTimeRange(type, item.start_time, item.end_time)} · Dal{" "}
                  {formatDateIt(item.start)}
                  {item.end.trim() ? ` al ${formatDateIt(item.end)}` : " (a tempo indeterminato)"}
                </p>
                {(item.min_weeks.trim() || item.max_weeks.trim()) && (
                  <p className="text-sm text-muted-foreground">
                    Durata: {item.min_weeks.trim() ? `min ${item.min_weeks.trim()} sett.` : ""}
                    {item.min_weeks.trim() && item.max_weeks.trim() ? " · " : ""}
                    {item.max_weeks.trim() ? `max ${item.max_weeks.trim()} sett.` : ""}
                  </p>
                )}
              </li>
            );
          })}
        </ul>
      </section>

      <section aria-labelledby="summary-habits" className="rounded-xl border border-border p-4">
        <div className="flex items-center justify-between gap-2 border-b border-border pb-3">
          <h3 id="summary-habits" className="text-lg font-bold">
            7. Abitudini, presentazione e privacy
          </h3>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => onEditStep(7)}
            aria-label="Modifica abitudini e presentazione"
            className="min-h-10 gap-1.5"
          >
            <Pencil className="size-3.5" aria-hidden="true" />
            Modifica
          </Button>
        </div>
        <dl className="mt-3 grid gap-3 text-base sm:grid-cols-2">
          <div>
            <dt className="text-sm text-muted-foreground">Disponibilità con animali</dt>
            <dd className="font-medium">{state.ok_with_pets ? "Sì" : "No"}</dd>
          </div>
          <div>
            <dt className="text-sm text-muted-foreground">Fumo</dt>
            <dd className="font-medium">{state.smoker ? "Sì" : "No"}</dd>
          </div>
          <div className="sm:col-span-2">
            <dt className="text-sm text-muted-foreground">Stili di cucina</dt>
            <dd className="font-medium">
              {state.cooking_styles.length > 0
                ? state.cooking_styles.join(", ")
                : "Nessuno indicato"}
            </dd>
          </div>
          <div className="sm:col-span-2">
            <dt className="text-sm text-muted-foreground">Diete gestite</dt>
            <dd className="font-medium">
              {state.diets_handled.length > 0
                ? state.diets_handled.map((diet) => DIET_LABELS[diet]).join(", ")
                : "Nessuna indicata"}
            </dd>
          </div>
          <div className="sm:col-span-2">
            <dt className="text-sm text-muted-foreground">Presentazione</dt>
            <dd className="whitespace-pre-wrap font-medium">
              {state.bio.trim() ? state.bio.trim() : "Nessuna presentazione inserita"}
            </dd>
          </div>
          <div className="sm:col-span-2">
            <dt className="text-sm text-muted-foreground">Informativa sulla privacy</dt>
            <dd className="font-medium">
              {state.privacy_accepted ? "Accettata" : "Non accettata"}
            </dd>
          </div>
        </dl>
      </section>
    </div>
  );
}

export interface ConfirmationViewProps {
  summary: CaregiverSummary;
}

export function ConfirmationView({ summary }: ConfirmationViewProps) {
  return (
    <Card className="border-brand/40 shadow-sm">
      <CardHeader className="gap-3">
        <div className="flex items-center gap-2 text-brand">
          <CheckCircle2 className="size-7 shrink-0" aria-hidden="true" />
          <span className="text-sm font-bold tracking-wide uppercase">Candidatura ricevuta</span>
        </div>
        <CardTitle>
          <h2 className="text-2xl font-bold text-foreground">
            Grazie, {summary.first_name}! Ti contatteremo per un colloquio.
          </h2>
        </CardTitle>
        <CardDescription className="text-base text-foreground/85">
          Abbiamo registrato la tua candidatura e creato il tuo account. Un nostro operatore
          esaminerà il tuo profilo e ti ricontatterà al più presto per fissare un colloquio
          conoscitivo.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-5">
        <div
          role="status"
          aria-live="polite"
          className="rounded-lg border border-brand/30 bg-brand/5 p-4 text-base text-foreground"
        >
          Stato della candidatura: <strong>In attesa di valutazione</strong>. Puoi accedere
          all&apos;area riservata con l&apos;email e la password che hai scelto.
        </div>
        <div className="flex flex-wrap gap-3">
          <Button asChild size="lg" className="min-h-12 text-base">
            <Link href="/login">Vai all&apos;accesso</Link>
          </Button>
          <Button asChild variant="outline" size="lg" className="min-h-12 text-base">
            <Link href="/">Torna alla home</Link>
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

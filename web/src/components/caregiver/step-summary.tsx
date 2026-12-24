"use client";

import type { ReactNode } from "react";
import Link from "next/link";
import { CheckCircle2, Pencil } from "lucide-react";

import { formatPlace } from "@/components/address/address";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useTranslator } from "@/lib/i18n/context";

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

interface SummarySectionProps {
  id: string;
  title: string;
  editLabel?: string;
  /** Without it there is no "Modifica" button. */
  onEdit?: () => void;
  headingLevel?: "h2" | "h3";
  children: ReactNode;
}

export function SummarySection({
  id,
  title,
  editLabel,
  onEdit,
  headingLevel: Heading = "h3",
  children,
}: SummarySectionProps) {
  const { t } = useTranslator();
  return (
    <section aria-labelledby={id} className="rounded-xl border border-border p-4">
      <div className="flex items-center justify-between gap-2 border-b border-border pb-3">
        <Heading id={id} className="text-lg font-bold">
          {title}
        </Heading>
        {onEdit && (
          <Button
            type="button"
            variant="outline"
            size="lg"
            onClick={onEdit}
            aria-label={editLabel}
            className="min-h-11 gap-1.5 text-base"
          >
            <Pencil className="size-3.5" aria-hidden="true" />
            {t("Modifica")}
          </Button>
        )}
      </div>
      {children}
    </section>
  );
}

export function LocationSummary({ state, place }: { state: CaregiverFormState; place?: string }) {
  const { t } = useTranslator();
  return (
    <dl className="mt-3 grid gap-2 text-base sm:grid-cols-2">
      <div>
        <dt className="text-base text-muted-foreground">{t("Indirizzo")}</dt>
        <dd className="font-medium">
          {place ??
            (state.municipality
              ? formatPlace({ municipality: state.municipality, address: state.address })
              : state.municipality_code)}
        </dd>
      </div>
      <div>
        <dt className="text-base text-muted-foreground">{t("Raggio di spostamento")}</dt>
        <dd className="font-medium">{t("Fino a {km} km", { km: state.max_distance_km.trim() })}</dd>
      </div>
      <div>
        <dt className="text-base text-muted-foreground">{t("Patente di guida")}</dt>
        <dd className="font-medium">{state.has_driving_license ? t("Sì") : t("No")}</dd>
      </div>
      <div>
        <dt className="text-base text-muted-foreground">{t("Auto propria")}</dt>
        <dd className="font-medium">{state.has_car ? t("Sì") : t("No")}</dd>
      </div>
    </dl>
  );
}

export function LanguagesSummary({ state }: { state: CaregiverFormState }) {
  const { locale, label } = useTranslator();
  return (
    <ul className="mt-3 flex flex-wrap gap-2">
      {state.languages.map((item) => (
        <li key={item.id}>
          <Badge variant="secondary" className="h-auto px-3 py-1 text-base whitespace-normal">
            {languageLabel(item.language, locale)} —{" "}
            {item.level ? label(LANGUAGE_LEVEL_LABELS[item.level as LanguageLevel]) : "—"}
          </Badge>
        </li>
      ))}
    </ul>
  );
}

export function SkillsSummary({
  state,
  skillLabels,
}: {
  state: CaregiverFormState;
  skillLabels: ReadonlyMap<Skill, SkillOut>;
}) {
  const { t, label } = useTranslator();
  const selectedSkills = (
    Object.entries(state.skills) as Array<[Skill, { selected: boolean; years_experience: string }]>
  ).filter(([, draft]) => draft?.selected);

  if (selectedSkills.length === 0)
    return (
      <p className="mt-3 text-base text-muted-foreground">{t("Nessuna competenza selezionata.")}</p>
    );
  return (
    <ul className="mt-3 flex flex-col gap-1.5 text-base">
      {selectedSkills.map(([code, draft]) => {
        const years = Number(draft.years_experience.trim());
        const yearsText = years === 1 ? t("1 anno") : t("{n} anni", { n: years });
        return (
          <li key={code} className="flex items-baseline justify-between gap-2">
            <span>{label(skillLabels.get(code)?.label_it ?? code)}</span>
            <span className="text-base font-medium text-muted-foreground">{yearsText}</span>
          </li>
        );
      })}
    </ul>
  );
}

export function AvailabilitySummary({ state }: { state: CaregiverFormState }) {
  const translator = useTranslator();
  const { locale, t, label } = translator;
  return (
    <ul className="mt-3 flex flex-col gap-3 text-base">
      {state.availabilities.map((item) => {
        const type = item.type as AvailabilityType;
        return (
          <li key={item.id} className="rounded-lg bg-muted/40 p-3">
            <p className="font-medium">
              {label(AVAILABILITY_TYPE_LABELS[type])} — {formatWeekdays(item.weekdays, translator)}
            </p>
            <p className="text-base text-muted-foreground">
              {t("Orario")}: {formatTimeRange(type, item.start_time, item.end_time, t)} ·{" "}
              {item.end.trim()
                ? t("Dal {start} al {end}", {
                    start: formatDateIt(item.start, locale),
                    end: formatDateIt(item.end, locale),
                  })
                : t("Dal {start} (a tempo indeterminato)", {
                    start: formatDateIt(item.start, locale),
                  })}
            </p>
            {(item.min_weeks.trim() || item.max_weeks.trim()) && (
              <p className="text-base text-muted-foreground">
                {t("Durata")}:{" "}
                {item.min_weeks.trim() && t("min {n} sett.", { n: item.min_weeks.trim() })}
                {item.min_weeks.trim() && item.max_weeks.trim() ? " · " : ""}
                {item.max_weeks.trim() && t("max {n} sett.", { n: item.max_weeks.trim() })}
              </p>
            )}
          </li>
        );
      })}
    </ul>
  );
}

export function HabitsSummary({
  state,
  showPrivacy = false,
}: {
  state: CaregiverFormState;
  showPrivacy?: boolean;
}) {
  const { t, label } = useTranslator();
  return (
    <dl className="mt-3 grid gap-3 text-base sm:grid-cols-2">
      <div>
        <dt className="text-base text-muted-foreground">{t("Disponibilità con animali")}</dt>
        <dd className="font-medium">{state.ok_with_pets ? t("Sì") : t("No")}</dd>
      </div>
      <div>
        <dt className="text-base text-muted-foreground">{t("Fumo")}</dt>
        <dd className="font-medium">{state.smoker ? t("Sì") : t("No")}</dd>
      </div>
      <div className="sm:col-span-2">
        <dt className="text-base text-muted-foreground">{t("Stili di cucina")}</dt>
        <dd className="font-medium">
          {state.cooking_styles.length > 0
            ? state.cooking_styles.map(label).join(", ")
            : t("Nessuno indicato")}
        </dd>
      </div>
      <div className="sm:col-span-2">
        <dt className="text-base text-muted-foreground">{t("Diete gestite")}</dt>
        <dd className="font-medium">
          {state.diets_handled.length > 0
            ? state.diets_handled.map((diet) => label(DIET_LABELS[diet])).join(", ")
            : t("Nessuna indicata")}
        </dd>
      </div>
      <div className="sm:col-span-2">
        <dt className="text-base text-muted-foreground">{t("Presentazione")}</dt>
        <dd className="whitespace-pre-wrap font-medium">
          {state.bio.trim() ? state.bio.trim() : t("Nessuna presentazione inserita")}
        </dd>
      </div>
      {showPrivacy && (
        <div className="sm:col-span-2">
          <dt className="text-base text-muted-foreground">{t("Informativa sulla privacy")}</dt>
          <dd className="font-medium">
            {state.privacy_accepted ? t("Accettata") : t("Non accettata")}
          </dd>
        </div>
      )}
    </dl>
  );
}

export interface SummaryStepProps {
  state: CaregiverFormState;
  skillLabels: ReadonlyMap<Skill, SkillOut>;
  onEditStep: (step: StepNumber) => void;
}

export function SummaryStep({ state, skillLabels, onEditStep }: SummaryStepProps) {
  const { locale, t, label } = useTranslator();
  return (
    <div className="flex flex-col gap-5">
      <SummarySection
        id="summary-personal"
        title={t("1. Dati personali")}
        editLabel={t("Modifica dati personali")}
        onEdit={() => onEditStep(1)}
      >
        <dl className="mt-3 grid gap-2 text-base sm:grid-cols-2">
          <div>
            <dt className="text-base text-muted-foreground">{t("Nome e cognome")}</dt>
            <dd className="font-medium">
              {state.first_name.trim()} {state.last_name.trim()}
            </dd>
          </div>
          <div>
            <dt className="text-base text-muted-foreground">{t("Data di nascita")}</dt>
            <dd className="font-medium">
              {state.birth_date ? formatDateIt(state.birth_date, locale) : "—"}
            </dd>
          </div>
          <div>
            <dt className="text-base text-muted-foreground">{t("Genere")}</dt>
            <dd className="font-medium">
              {state.gender ? label(GENDER_LABELS[state.gender as Gender]) : "—"}
            </dd>
          </div>
          <div>
            <dt className="text-base text-muted-foreground">{t("Email")}</dt>
            <dd className="break-all font-medium">{state.email.trim()}</dd>
          </div>
          <div>
            <dt className="text-base text-muted-foreground">{t("Telefono")}</dt>
            <dd className="font-medium">{state.phone.trim()}</dd>
          </div>
          <div>
            <dt className="text-base text-muted-foreground">{t("Password")}</dt>
            <dd className="font-medium">{t("Impostata (nascosta per sicurezza)")}</dd>
          </div>
        </dl>
      </SummarySection>

      <SummarySection
        id="summary-location"
        title={t("2. Zona e spostamenti")}
        editLabel={t("Modifica zona e spostamenti")}
        onEdit={() => onEditStep(2)}
      >
        <LocationSummary state={state} />
      </SummarySection>

      <SummarySection
        id="summary-languages"
        title={t("3. Lingue")}
        editLabel={t("Modifica lingue")}
        onEdit={() => onEditStep(3)}
      >
        <LanguagesSummary state={state} />
      </SummarySection>

      <SummarySection
        id="summary-skills"
        title={t("4. Competenze")}
        editLabel={t("Modifica competenze")}
        onEdit={() => onEditStep(4)}
      >
        <SkillsSummary state={state} skillLabels={skillLabels} />
      </SummarySection>

      <SummarySection
        id="summary-qualifications"
        title={t("5. Qualifiche")}
        editLabel={t("Modifica qualifiche")}
        onEdit={() => onEditStep(5)}
      >
        {state.qualifications.length === 0 ? (
          <p className="mt-3 text-base text-muted-foreground">{t("Nessuna qualifica inserita.")}</p>
        ) : (
          <ul className="mt-3 flex flex-col gap-3 text-base">
            {state.qualifications.map((item) => (
              <li key={item.id} className="rounded-lg bg-muted/40 p-3">
                <p className="font-medium">
                  {item.type
                    ? label(QUALIFICATION_TYPE_LABELS[item.type as QualificationType])
                    : "—"}
                  {item.title.trim() ? ` — ${item.title.trim()}` : ""}
                </p>
                <p className="text-base text-muted-foreground">
                  {t("Ente")}: {item.issuer.trim()} ·{" "}
                  {t("Rilasciata il {date}", { date: formatDateIt(item.issued_on, locale) })} ·{" "}
                  {item.expires_on.trim()
                    ? t("Scadenza: {date}", { date: formatDateIt(item.expires_on, locale) })
                    : t("Nessuna scadenza")}
                </p>
              </li>
            ))}
          </ul>
        )}
      </SummarySection>

      <SummarySection
        id="summary-availabilities"
        title={t("6. Disponibilità")}
        editLabel={t("Modifica disponibilità")}
        onEdit={() => onEditStep(6)}
      >
        <AvailabilitySummary state={state} />
      </SummarySection>

      <SummarySection
        id="summary-habits"
        title={t("7. Abitudini, presentazione e privacy")}
        editLabel={t("Modifica abitudini e presentazione")}
        onEdit={() => onEditStep(7)}
      >
        <HabitsSummary state={state} showPrivacy />
      </SummarySection>
    </div>
  );
}

export interface ConfirmationViewProps {
  summary: CaregiverSummary;
}

export function ConfirmationView({ summary }: ConfirmationViewProps) {
  const { t } = useTranslator();
  return (
    <Card className="border-brand/40 shadow-sm">
      <CardHeader className="gap-3">
        <div className="flex items-center gap-2 text-brand">
          <CheckCircle2 className="size-7 shrink-0" aria-hidden="true" />
          <span className="text-base font-bold tracking-wide uppercase">
            {t("Candidatura ricevuta")}
          </span>
        </div>
        <CardTitle>
          <h2 className="text-2xl font-bold text-foreground">
            {t("Grazie, {name}! Ti contatteremo per un colloquio.", { name: summary.first_name })}
          </h2>
        </CardTitle>
        <CardDescription className="text-base text-foreground/85">
          {t(
            "Abbiamo registrato la tua candidatura e creato il tuo account. Un nostro operatore esaminerà il tuo profilo e ti ricontatterà al più presto per fissare un colloquio conoscitivo.",
          )}
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-5">
        <div
          role="status"
          aria-live="polite"
          className="rounded-lg border border-brand/30 bg-brand/5 p-4 text-base text-foreground"
        >
          {t("Stato della candidatura")}: <strong>{t("In attesa di valutazione")}</strong>.{" "}
          {t("Non devi fare altro: conserva l'email e la password che hai scelto.")}
        </div>
        <div className="flex flex-wrap gap-3">
          <Button asChild size="lg" className="min-h-12 text-base">
            <Link href="/login?next=/badante">{t("Vai al tuo profilo")}</Link>
          </Button>
          <Button asChild variant="outline" size="lg" className="min-h-12 text-base">
            <Link href="/">{t("Torna alla home")}</Link>
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

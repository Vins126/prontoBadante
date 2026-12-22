"use client";

import { useLayoutEffect, useState, type ReactNode } from "react";

import {
  availabilityTypeLabel,
  dietLabel,
  formatDateIt,
  formatTimeRange,
  formatWeekdays,
  genderLabel,
  languageLabel,
  staffAddress,
} from "@/components/requests/labels";
import { BackLink } from "@/components/staff/back-link";
import { PersonalDataCard } from "@/components/staff/personal-data";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { api, unwrap, useApi } from "@/lib/api/client";

import { ContactsEditor, SkillsCheck } from "./contacts";
import { languageLevel, skillLabel, type Caregiver } from "./labels";
import { Qualification, Review } from "./review";
import { StatusBadge } from "./status-badge";

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-2">
      <h2 className="text-lg font-bold">{title}</h2>
      {children}
    </section>
  );
}

interface ProfileProps {
  profile: Caregiver;
  onRefresh: (message: string) => void;
}

function Profile({ profile, onRefresh }: ProfileProps) {
  return (
    <Card className="min-w-0 gap-5 p-5">
      <Section title="Dati personali">
        <p>
          {formatDateIt(profile.birth_date)} · {genderLabel[profile.gender]}
        </p>
        <p>Telefono: {profile.phone}</p>
        <p>Email: {profile.email}</p>
        <p>
          {profile.address ? "Indirizzo" : "Comune"}:{" "}
          {staffAddress(profile.address, profile.municipality_name)} · Raggio di{" "}
          {profile.max_distance_km} km
        </p>
        <ContactsEditor
          profile={profile}
          onSaved={() => onRefresh("Contatti e raggio aggiornati.")}
        />
        {profile.bio && (
          <blockquote className="border-l-4 border-brand pl-3 whitespace-pre-wrap">
            {profile.bio}
          </blockquote>
        )}
      </Section>
      <Section title="Competenze ed esperienza">
        {profile.skills_changed_at && (
          <SkillsCheck
            profile={profile}
            onChecked={() => onRefresh("Competenze segnate come controllate.")}
          />
        )}
        {profile.skills.length ? (
          <ul className="space-y-1">
            {profile.skills.map(({ skill, years_experience: years }) => (
              <li key={skill} className="flex justify-between gap-3">
                {skillLabel[skill]}{" "}
                <span className="shrink-0 font-bold">
                  {years} {years === 1 ? "anno" : "anni"}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p>Nessuna competenza indicata.</p>
        )}
      </Section>
      <Section title="Lingue">
        <p>
          {profile.languages
            .map(({ language, level }) => `${languageLabel(language)} (${languageLevel[level]})`)
            .join(", ") || "Nessuna lingua indicata."}
        </p>
      </Section>
      <Section title="Disponibilità">
        {!profile.availabilities.length && <p>Nessuna disponibilità indicata.</p>}
        {profile.availabilities.map(({ id, type, period, schedule, min_weeks, max_weeks }) => (
          <div key={id}>
            <p>
              <strong>{availabilityTypeLabel[type]}</strong> · {formatWeekdays(schedule.weekdays)}{" "}
              {formatTimeRange(schedule.start_time, schedule.end_time)}
            </p>
            <p>
              Dal {formatDateIt(period.start)}{" "}
              {period.end ? `al ${formatDateIt(period.end)}` : "senza scadenza"}
            </p>
            {min_weeks && <p>Settimane minime: {min_weeks}</p>}
            {max_weeks && <p>Settimane massime: {max_weeks}</p>}
          </div>
        ))}
      </Section>
      {profile.commitments.length > 0 && (
        <Section title="Impegni in corso">
          <ul className="space-y-1">
            {profile.commitments.map(({ care_type, schedule, period }, index) => (
              <li key={index}>
                <strong>{availabilityTypeLabel[care_type]}</strong> ·{" "}
                {formatWeekdays(schedule.weekdays)}{" "}
                {formatTimeRange(schedule.start_time, schedule.end_time)} · dal{" "}
                {formatDateIt(period.start)}
                {period.end && ` al ${formatDateIt(period.end)}`}
              </li>
            ))}
          </ul>
          <p>In questi orari non viene proposta ad altre famiglie.</p>
        </Section>
      )}
      <Section title="Preferenze e abitudini">
        <p>
          Patente: {profile.has_driving_license ? "sì" : "no"} · Auto propria:{" "}
          {profile.has_car ? "sì" : "no"}
        </p>
        <p>
          Disponibile con animali: {profile.ok_with_pets ? "sì" : "no"} · Fuma:{" "}
          {profile.smoker ? "sì" : "no"}
        </p>
        <p>Stili di cucina: {profile.cooking_styles.join(", ") || "non indicati"}</p>
        <p>
          Diete gestite:{" "}
          {profile.diets_handled.map((diet) => dietLabel[diet]).join(", ") || "non indicate"}
        </p>
      </Section>
    </Card>
  );
}

export function CaregiverDetail({ id }: { id: string }) {
  const valid = /^[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}$/i.test(id);
  const [notice, setNotice] = useState("");
  // Set by a verification made on this page: reloading the profile would lose the draft note.
  const [certifiedId, setCertifiedId] = useState("");
  // Avoid announcing an old decision when Next restores a hidden profile.
  useLayoutEffect(() => () => setNotice(""), []);
  const {
    data: profile,
    error,
    isValidating,
    refetch,
  } = useApi(
    async (signal) =>
      unwrap(
        await api.GET("/caregivers/{caregiver_id}", {
          params: { path: { caregiver_id: id } },
          signal,
          cache: "no-store",
        }),
      ),
    [id],
    { enabled: valid },
  );

  function refreshProfile(message: string) {
    setNotice(message);
    refetch();
  }

  return (
    <main className="mx-auto w-full max-w-6xl space-y-5 px-4 py-8 wrap-anywhere sm:px-6">
      <BackLink href="/operatore/badanti">Torna alle badanti</BackLink>
      {!valid || error?.status === 404 ? (
        <h1 role="alert">Profilo badante non trovato.</h1>
      ) : isValidating ? (
        <p role="status">Caricamento profilo…</p>
      ) : error ? (
        <div className="space-y-3">
          <p role="alert" className="text-destructive">
            {error.message}
          </p>
          <Button onClick={refetch}>Riprova</Button>
        </div>
      ) : (
        profile && (
          <>
            <div>
              <div className="flex flex-wrap items-center gap-3">
                <h1 className="text-2xl font-bold tracking-tight">
                  {profile.first_name} {profile.last_name}
                </h1>
                <StatusBadge status={profile.status} />
              </div>
              <p className="text-sm text-muted-foreground">
                Candidatura del {formatDateIt(profile.created_at)}
              </p>
              {notice && (
                <p
                  role="status"
                  tabIndex={-1}
                  ref={(node) => node?.focus()}
                  className="mt-2 text-sm font-bold text-brand"
                >
                  {notice}
                </p>
              )}
            </div>
            <div className="grid items-start gap-5 lg:grid-cols-[3fr_2fr]">
              <Profile profile={profile} onRefresh={refreshProfile} />
              <div className="min-w-0 space-y-5">
                <Card className="p-5">
                  <Section title="Qualifiche">
                    {profile.qualifications.length ? (
                      <ul className="divide-y">
                        {profile.qualifications.map((item) => (
                          <Qualification
                            key={item.id}
                            caregiverId={id}
                            item={item}
                            onVerified={(verified) => {
                              if (verified.allows_activation) setCertifiedId(id);
                            }}
                            onRefresh={refreshProfile}
                          />
                        ))}
                      </ul>
                    ) : (
                      <p>Nessuna qualifica indicata.</p>
                    )}
                  </Section>
                </Card>
                <Card className="p-5">
                  <Review
                    profile={profile}
                    certified={
                      certifiedId === id ||
                      profile.qualifications.some((item) => item.allows_activation)
                    }
                    onRefresh={refreshProfile}
                  />
                </Card>
                <PersonalDataCard
                  kind="caregiver"
                  id={id}
                  blocked={
                    profile.status === "busy" || profile.commitments.length > 0
                      ? "Per cancellare i dati, prima registra la fine del rapporto con la famiglia."
                      : undefined
                  }
                />
              </div>
            </div>
          </>
        )
      )}
    </main>
  );
}

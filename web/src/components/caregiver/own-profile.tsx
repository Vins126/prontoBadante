"use client";

/** The caregiver's own page: status, profile by sections, availability (#88). */
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from "react";
import { AlertCircle, LogOut, Plus, Trash2 } from "lucide-react";

import { staffAddress } from "@/components/requests/labels";
import {
  clearStaffDrafts,
  readStaffDraft,
  staffDraftKey,
  writeStaffDraft,
} from "@/components/staff/drafts";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  api,
  extractFieldErrors,
  isUnauthorizedError,
  toApiError,
  unwrap,
  unwrapVoid,
  useApi,
} from "@/lib/api/client";

import { CaregiverStepFields, useCaregiverFields } from "./caregiver-fields";
import {
  buildCaregiverApplicationPayload,
  createEmptyQualification,
  errorLabelForKey,
  fieldIdForErrorKey,
  normalizeServerFieldErrors,
  type CaregiverFormState,
  type ValidationErrors,
} from "./form-state";
import {
  AVAILABILITY_TYPE_LABELS,
  GENDER_LABELS,
  QUALIFICATION_TYPE_LABELS,
  formatDateIt,
  formatTimeRange,
  formatWeekdays,
  type MunicipalityOut,
} from "./labels";
import {
  SECTION_STEP,
  formStateFromProfile,
  isEditableSection,
  profilePayload,
  validateSection,
  type EditableSection,
  type OwnCaregiver,
} from "./own-profile-state";
import { QualificationFile } from "./qualification-file";
import {
  AvailabilitySummary,
  HabitsSummary,
  LanguagesSummary,
  LocationSummary,
  SkillsSummary,
  SummarySection,
} from "./step-summary";
import { restoreFormState } from "./storage";

const LOGIN = "/login?next=/badante";

const STATUS: Readonly<Record<OwnCaregiver["status"], { label: string; text: string }>> = {
  candidate: {
    label: "In attesa di valutazione",
    text: "Un operatore guarderà il tuo profilo e ti contatterà per un colloquio.",
  },
  active: { label: "Attivo", text: "Possiamo proporti alle famiglie che cercano assistenza." },
  busy: { label: "Occupato", text: "Stai già seguendo una famiglia: non ti proponiamo ad altre." },
  suspended: {
    label: "In pausa",
    text: "Per ora non ti proponiamo alle famiglie. Per riattivare il profilo parla con un operatore.",
  },
  rejected: {
    label: "Non accettato",
    text: "La candidatura non è stata accettata. Per saperne di più parla con un operatore.",
  },
};

interface Draft {
  section: EditableSection;
  state: CaregiverFormState;
}

const isStoredDraft = (value: unknown): value is Draft =>
  typeof value === "object" &&
  value !== null &&
  "state" in value &&
  isEditableSection((value as Draft).section);

const getMe = async (signal?: AbortSignal) =>
  unwrap(await api.GET("/caregivers/me", { signal, cache: "no-store" }));

/** The town with its province and postcode, which the profile does not carry. */
async function findMunicipality(profile: OwnCaregiver): Promise<MunicipalityOut> {
  const found = unwrap(
    await api.GET("/reference/municipalities", {
      params: { query: { q: profile.municipality_name, limit: 50 } },
    }),
  ).find((item) => item.istat_code === profile.municipality_code);
  if (!found) throw new Error("municipality of the profile not found");
  return found;
}

export function OwnProfile() {
  const router = useRouter();
  const me = useApi(async (signal) => unwrap(await api.GET("/auth/me", { signal })), []);
  const isCaregiver = me.data?.role === "caregiver";
  const profile = useApi(getMe, [me.data?.id], { enabled: isCaregiver });
  const [logoutError, setLogoutError] = useState("");
  const error = me.error ?? profile.error;
  const signedOut = isUnauthorizedError(error);

  useEffect(() => {
    if (signedOut) router.replace(LOGIN);
  }, [signedOut, router]);

  async function logout() {
    try {
      unwrapVoid(await api.POST("/auth/logout"));
    } catch (err: unknown) {
      const problem = toApiError(err);
      if (problem.status !== 401) {
        setLogoutError(problem.message);
        return;
      }
    }
    clearStaffDrafts();
    router.replace("/login");
  }

  return (
    <div className="flex flex-col gap-5">
      <header className="flex items-center justify-between gap-3">
        <Link
          href="/"
          className="inline-flex min-h-11 items-center text-lg font-bold text-brand underline-offset-4 hover:underline"
        >
          prontoBadante
        </Link>
        {me.data && (
          <Button
            type="button"
            variant="outline"
            size="lg"
            onClick={() => void logout()}
            className="min-h-11 gap-1.5 text-base"
          >
            <LogOut className="size-4" aria-hidden="true" /> Esci
          </Button>
        )}
      </header>
      {logoutError && (
        <p role="alert" className="text-base font-medium text-destructive">
          {logoutError}
        </p>
      )}
      {me.data && !isCaregiver ? (
        <div className="flex flex-col gap-3">
          <h1 className="text-2xl font-bold">Questa pagina è riservata alle badanti</h1>
          <Link href="/operatore" className="text-base font-bold text-brand underline">
            Vai alle richieste
          </Link>
        </div>
      ) : error && !signedOut ? (
        <div className="flex flex-col items-start gap-3">
          <p role="alert" className="text-base text-destructive">
            {error.message}
          </p>
          <Button size="lg" onClick={me.error ? me.refetch : profile.refetch}>
            Riprova
          </Button>
        </div>
      ) : me.data && profile.data ? (
        <Sections userId={me.data.id} loaded={profile.data} />
      ) : (
        <p role="status" className="text-base">
          Caricamento del profilo…
        </p>
      )}
    </div>
  );
}

function Sections({ userId, loaded }: { userId: string; loaded: OwnCaregiver }) {
  const router = useRouter();
  const storageKey = staffDraftKey(userId, "own-profile");
  const [profile, setProfile] = useState(loaded);
  const [stored] = useState(() => readStaffDraft(storageKey, isStoredDraft));
  const [editing, setEditing] = useState<EditableSection | null>(stored?.section ?? null);
  const [state, setState] = useState<CaregiverFormState>(() =>
    stored ? restoreFormState(stored.state) : formStateFromProfile(loaded),
  );
  const [errors, setErrors] = useState<ValidationErrors>({});
  const [problem, setProblem] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const problemRef = useRef<HTMLDivElement>(null);
  const noticeRef = useRef<HTMLParagraphElement>(null);
  const fields = useCaregiverFields({ state, setState, errors, setErrors });
  const saved = formStateFromProfile(profile);

  // What is being written survives a reload and an expired session, until it is saved or logout.
  useEffect(() => {
    writeStaffDraft(storageKey, editing ? { section: editing, state } : undefined);
  }, [storageKey, editing, state]);
  useEffect(() => {
    if (problem) problemRef.current?.focus();
  }, [problem]);
  useEffect(() => {
    if (notice) noticeRef.current?.focus();
  }, [notice]);

  /** Runs one request at a time. An ended session leads to the login page and back here. */
  async function run(action: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setProblem("");
    setNotice("");
    try {
      await action();
    } catch (err: unknown) {
      const failure = toApiError(err);
      if (failure.status === 401) {
        router.replace(LOGIN);
        return;
      }
      setErrors(normalizeServerFieldErrors(extractFieldErrors(failure, failure.status), state));
      setProblem(failure.message);
    } finally {
      setBusy(false);
    }
  }

  const edit = (section: EditableSection) =>
    run(async () => {
      // Read again: an operator may have changed something since the page was opened.
      const current = await getMe();
      const next = formStateFromProfile(
        current,
        section === "place" ? await findMunicipality(current) : null,
      );
      if (section === "qualifications") next.qualifications = [createEmptyQualification()];
      setProfile(current);
      setErrors({});
      setState(next);
      setEditing(section);
    });

  function close() {
    setEditing(null);
    setErrors({});
    setProblem("");
  }

  const done = (message: string) => {
    close();
    setNotice(message);
  };

  function save(event: FormEvent) {
    event.preventDefault();
    if (!editing) return;
    // A cooking style typed but not added yet would be lost silently: add it first.
    const styles = editing === "habits" ? fields.addTypedCookingStyle() : state.cooking_styles;
    if (!styles) {
      document.getElementById("cooking-style-input")?.focus();
      return;
    }
    const toSave = { ...state, cooking_styles: styles };
    const found = validateSection(editing, toSave);
    setErrors(found);
    if (Object.keys(found).length > 0) {
      setProblem("");
      document.getElementById(fieldIdForErrorKey(Object.keys(found)[0]))?.focus();
      return;
    }
    void run(async () => {
      if (editing === "qualifications") {
        for (const [index, body] of buildCaregiverApplicationPayload(
          toSave,
        ).qualifications!.entries()) {
          unwrap(await api.POST("/caregivers/me/qualifications", { body }));
          // Sent ones leave the form: trying again after a failure must not add them twice.
          const sent = state.qualifications[index].id;
          setState((prev) => ({
            ...prev,
            qualifications: prev.qualifications.filter((item) => item.id !== sent),
          }));
        }
        setProfile(await getMe());
        done("Qualifica aggiunta. Un operatore controllerà l'originale.");
        return;
      }
      if (editing === "availabilities") {
        const body = buildCaregiverApplicationPayload(toSave).availabilities;
        unwrap(await api.PUT("/caregivers/me/availabilities", { body }));
        setProfile(await getMe());
      } else {
        const body = profilePayload(editing, toSave, await getMe());
        setProfile(unwrap(await api.PUT("/caregivers/me", { body })));
      }
      done("Modifiche salvate.");
    });
  }

  const removeQualification = (id: string) =>
    run(async () => {
      unwrapVoid(
        await api.DELETE("/caregivers/me/qualifications/{qualification_id}", {
          params: { path: { qualification_id: id } },
        }),
      );
      setProfile(await getMe());
      setNotice("Qualifica tolta.");
    });

  const status = STATUS[profile.status];
  const certified = profile.qualifications.some((item) => item.allows_activation);

  /** One section: what is saved, or its form. */
  const section = (id: EditableSection, title: string, editLabel: string, summary: ReactNode) => (
    <SummarySection
      id={`own-${id}`}
      title={title}
      editLabel={editLabel}
      headingLevel="h2"
      onEdit={editing || busy ? undefined : () => void edit(id)}
    >
      {editing === id ? (
        <form onSubmit={save} noValidate className="mt-4 flex flex-col gap-5">
          {id === "contacts" ? (
            <PhoneField
              value={state.phone}
              error={errors.phone}
              onChange={(phone) => {
                setState((prev) => ({ ...prev, phone }));
                fields.clearFieldError("phone");
              }}
            />
          ) : (
            <CaregiverStepFields
              step={SECTION_STEP[id]}
              fields={fields}
              showApplicationNotes={false}
            />
          )}
          <div className="flex flex-wrap gap-3 border-t border-border pt-4">
            <Button type="submit" disabled={busy} className="min-h-12 px-6 text-lg font-bold">
              {busy ? "Salvataggio…" : "Salva"}
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={busy}
              onClick={close}
              className="min-h-12 px-6 text-lg"
            >
              Annulla
            </Button>
          </div>
        </form>
      ) : (
        summary
      )}
    </SummarySection>
  );

  const generalErrors = Object.entries(errors);

  return (
    <>
      <div className="flex flex-col gap-3">
        <h1 className="text-3xl font-bold text-brand">Il mio profilo</h1>
        <div className="flex flex-col gap-1 rounded-xl border border-brand/30 bg-brand/5 p-4 text-base">
          <p>
            Stato: <strong>{status.label}</strong>
          </p>
          <p>{status.text}</p>
          {!certified && profile.status !== "rejected" && (
            <p>
              Per essere proposta serve almeno un attestato regionale, una qualifica OSS o UNI
              11766, valida e controllata da un operatore.
            </p>
          )}
        </div>
        {notice && (
          <p
            ref={noticeRef}
            role="status"
            tabIndex={-1}
            className="text-base font-bold text-brand outline-none"
          >
            {notice}
          </p>
        )}
        {problem && (
          <div
            ref={problemRef}
            role="alert"
            tabIndex={-1}
            className="flex items-start gap-2.5 rounded-xl border-2 border-destructive/50 bg-destructive/10 p-4 text-base text-destructive outline-none"
          >
            <AlertCircle className="mt-0.5 size-5 shrink-0" aria-hidden="true" />
            <div>
              <p className="font-bold">{problem}</p>
              {generalErrors.length > 0 && (
                <ul className="list-disc pl-5">
                  {generalErrors.map(([key, message]) => (
                    <li key={key}>
                      {errorLabelForKey(key)}: {message}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        )}
      </div>

      <SummarySection id="own-personal" title="Dati personali" headingLevel="h2">
        <dl className="mt-3 grid gap-2 text-base sm:grid-cols-2">
          <Fact term="Nome e cognome">
            {profile.first_name} {profile.last_name}
          </Fact>
          <Fact term="Data di nascita">{formatDateIt(profile.birth_date)}</Fact>
          <Fact term="Genere">{GENDER_LABELS[profile.gender]}</Fact>
          <Fact term="Email">
            <span className="break-all">{profile.email}</span>
          </Fact>
        </dl>
        <p className="mt-3 text-base text-muted-foreground">
          Per cambiare questi dati parla con un operatore.
        </p>
      </SummarySection>

      {section(
        "availabilities",
        "Disponibilità",
        "Modifica disponibilità",
        profile.availabilities.length ? (
          <AvailabilitySummary state={saved} />
        ) : (
          <Empty>Nessuna disponibilità indicata.</Empty>
        ),
      )}
      {profile.commitments.length > 0 && (
        <SummarySection id="own-commitments" title="I tuoi impegni" headingLevel="h2">
          <ul className="mt-3 flex flex-col gap-3 text-base">
            {profile.commitments.map(({ care_type, schedule, period }, index) => (
              <li key={index} className="rounded-lg bg-muted/40 p-3">
                <p className="font-medium">
                  {AVAILABILITY_TYPE_LABELS[care_type]} — {formatWeekdays(schedule.weekdays)}
                </p>
                <p className="text-base text-muted-foreground">
                  Orario: {formatTimeRange(care_type, schedule.start_time, schedule.end_time)} · Dal{" "}
                  {formatDateIt(period.start)}
                  {period.end ? ` al ${formatDateIt(period.end)}` : " (a tempo indeterminato)"}
                </p>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-base text-muted-foreground">
            In questi orari non ti proponiamo ad altre famiglie.
          </p>
        </SummarySection>
      )}
      {section(
        "contacts",
        "Telefono",
        "Modifica telefono",
        <p className="mt-3 text-base font-medium">{profile.phone}</p>,
      )}
      {section(
        "place",
        "Zona e spostamenti",
        "Modifica zona e spostamenti",
        <LocationSummary
          state={saved}
          place={staffAddress(profile.address, profile.municipality_name)}
        />,
      )}
      {section(
        "languages",
        "Lingue",
        "Modifica lingue",
        profile.languages.length ? (
          <LanguagesSummary state={saved} />
        ) : (
          <Empty>Nessuna lingua indicata.</Empty>
        ),
      )}
      {section(
        "skills",
        "Competenze",
        "Modifica competenze",
        <>
          <SkillsSummary state={saved} skillLabels={fields.skillMap} />
          {profile.skills_changed_at && (
            <p className="mt-3 text-base text-muted-foreground">
              Un operatore controllerà le competenze che hai cambiato.
            </p>
          )}
        </>,
      )}

      <SummarySection id="own-qualifications" title="Qualifiche" headingLevel="h2">
        {profile.qualifications.length === 0 && <Empty>Nessuna qualifica inserita.</Empty>}
        <ul className="mt-3 flex flex-col gap-3 text-base">
          {profile.qualifications.map((item) => (
            <li key={item.id} className="flex flex-col gap-2 rounded-lg bg-muted/40 p-3">
              <p className="font-medium">
                {QUALIFICATION_TYPE_LABELS[item.type]}
                {item.title ? ` — ${item.title}` : ""}
              </p>
              <p>
                Ente: {item.issuer} · Rilasciata il {formatDateIt(item.issued_on)}
                {item.expires_on ? ` · Scadenza: ${formatDateIt(item.expires_on)}` : ""}
              </p>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <Badge variant={item.verified_at ? "default" : "outline"} className="text-sm">
                  {item.verified_at ? "Verificata" : "Da verificare"}
                </Badge>
                {!editing && (
                  <RemoveQualification
                    label={QUALIFICATION_TYPE_LABELS[item.type]}
                    disabled={busy}
                    onRemove={() => void removeQualification(item.id)}
                  />
                )}
              </div>
              {!editing && (
                <QualificationFile
                  item={item}
                  name={item.title || QUALIFICATION_TYPE_LABELS[item.type]}
                  disabled={busy}
                  run={(action, message) =>
                    void run(async () => {
                      await action();
                      setProfile(await getMe());
                      setNotice(message);
                    })
                  }
                />
              )}
            </li>
          ))}
        </ul>
        {editing === "qualifications" ? (
          <form onSubmit={save} noValidate className="mt-4 flex flex-col gap-5">
            <CaregiverStepFields step={5} fields={fields} showApplicationNotes={false} />
            <div className="flex flex-wrap gap-3 border-t border-border pt-4">
              <Button
                type="submit"
                disabled={busy || state.qualifications.length === 0}
                className="min-h-12 px-6 text-lg font-bold"
              >
                {busy ? "Salvataggio…" : "Salva"}
              </Button>
              <Button
                type="button"
                variant="outline"
                disabled={busy}
                onClick={close}
                className="min-h-12 px-6 text-lg"
              >
                Annulla
              </Button>
            </div>
          </form>
        ) : (
          !editing && (
            <Button
              type="button"
              variant="outline"
              size="lg"
              disabled={busy}
              onClick={() => void edit("qualifications")}
              className="mt-4 min-h-12 gap-2 text-base"
            >
              <Plus className="size-4" aria-hidden="true" /> Aggiungi una qualifica
            </Button>
          )
        )}
      </SummarySection>

      {section(
        "habits",
        "Abitudini e presentazione",
        "Modifica abitudini e presentazione",
        <HabitsSummary state={saved} />,
      )}
    </>
  );
}

function Fact({ term, children }: { term: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-base text-muted-foreground">{term}</dt>
      <dd className="font-medium">{children}</dd>
    </div>
  );
}

const Empty = ({ children }: { children: ReactNode }) => (
  <p className="mt-3 text-base text-muted-foreground">{children}</p>
);

interface PhoneFieldProps {
  value: string;
  error?: string;
  onChange: (value: string) => void;
}

function PhoneField({ value, error, onChange }: PhoneFieldProps) {
  const errorId = useId();
  return (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor="phone" className="text-base font-medium">
        Telefono <span aria-hidden="true">*</span>
      </Label>
      <Input
        id="phone"
        type="tel"
        autoComplete="tel"
        required
        value={value}
        onChange={(event) => onChange(event.target.value)}
        aria-invalid={Boolean(error)}
        aria-describedby={error ? errorId : undefined}
        className="h-12 max-w-xs text-base"
      />
      {error && (
        <p id={errorId} className="text-base font-medium text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}

interface RemoveQualificationProps {
  label: string;
  disabled: boolean;
  onRemove: () => void;
}

/** Asks once more: what is removed has to be typed and verified again. */
function RemoveQualification({ label, disabled, onRemove }: RemoveQualificationProps) {
  const [asking, setAsking] = useState(false);
  if (!asking) {
    return (
      <Button
        type="button"
        variant="outline"
        size="lg"
        disabled={disabled}
        onClick={() => setAsking(true)}
        aria-label={`Togli ${label}`}
        className="min-h-11 gap-1.5 text-base"
      >
        <Trash2 className="size-4" aria-hidden="true" /> Togli
      </Button>
    );
  }
  return (
    <div role="group" aria-label={`Togliere ${label}?`} className="flex flex-wrap gap-2">
      <Button
        type="button"
        autoFocus
        variant="destructive"
        size="lg"
        disabled={disabled}
        onClick={() => {
          setAsking(false);
          onRemove();
        }}
        className="min-h-11 text-base"
      >
        Sì, togli
      </Button>
      <Button
        type="button"
        variant="outline"
        size="lg"
        onClick={() => setAsking(false)}
        className="min-h-11 text-base"
      >
        No, tieni
      </Button>
    </div>
  );
}

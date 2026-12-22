"use client";

import Link from "next/link";
import { useEffect, useRef, useState, useSyncExternalStore, type FormEvent } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  CheckCircle2,
  Info,
  Pencil,
  Phone,
  Send,
} from "lucide-react";

import { formatPlace } from "@/components/address/address";
import { AddressPicker } from "@/components/address/address-picker";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, extractFieldErrors, toApiError, unwrap } from "@/lib/api/client";

import {
  CARE_TYPE_OPTIONS,
  DIET_OPTIONS,
  FUNCTIONAL_NEED_OPTIONS,
  INTIMATE_CARE_OPTIONS,
  LANGUAGE_OPTIONS,
  RELATIONSHIP_OPTIONS,
  STEP_SUMMARY_TITLE,
  WEEKDAY_OPTIONS,
  labelForCareType,
  labelForDiet,
  labelForIntimateCare,
  labelForLanguage,
  labelForNeed,
  labelForRelationship,
  labelForWeekday,
} from "./labels";
import { MunicipalityCombobox } from "./municipality-combobox";
import { NeedIcon } from "./need-icon";
import { PhoneCallbackScreen } from "./phone-callback-screen";
import {
  describeTimes,
  timeOptions,
  timesForCareType,
  withSuggestedAnswers,
} from "./schedule-times";
import { clearFamilyDraft, loadFamilyDraft, saveFamilyDraft } from "./storage";
import {
  DEFAULT_DRAFT,
  type CareRequestCreated,
  type Diet,
  type FamilyFormDraft,
  type FunctionalNeed,
  type StepId,
} from "./types";
import {
  MAX_COOKING_LENGTH,
  MAX_FREE_TEXT_LENGTH,
  MAX_NAME_LENGTH,
  MAX_RELIGIOUS_LENGTH,
  buildCareRequestPayload,
  findFirstInvalidStep,
  getActiveSteps,
  mapApiFieldToStep,
  todayInRomeIso,
  validateStep,
} from "./validation";

function formatIsoDateItalian(isoDate: string): string {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(isoDate)) return isoDate;
  const [year, month, day] = isoDate.split("-");
  return `${day}/${month}/${year}`;
}

/** A native list instead of a time input: always shows its real value, no typing needed. */
function TimeSelect({
  id,
  name,
  label,
  value,
  error,
  onChange,
}: {
  id: string;
  name: string;
  label: string;
  value: string;
  error?: string;
  onChange: (value: string) => void;
}) {
  const errorId = `${id}-error`;
  return (
    <div className="flex flex-col gap-2">
      <Label htmlFor={id} className="text-lg font-bold text-foreground">
        {label} <span aria-hidden="true">*</span>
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
          {error}
        </p>
      )}
    </div>
  );
}

const subscribeToNothing = () => () => {};

/** The saved answers live in sessionStorage, so the questions render only in the browser. */
export function FamilyRequestWizard() {
  const isBrowser = useSyncExternalStore(
    subscribeToNothing,
    () => true,
    () => false,
  );
  if (!isBrowser) {
    return (
      <p role="status" className="text-lg text-foreground">
        Prepariamo le domande...
      </p>
    );
  }
  return <WizardForm />;
}

function WizardForm() {
  const [saved] = useState(loadFamilyDraft);
  const [draft, setDraft] = useState<FamilyFormDraft>(() =>
    withSuggestedAnswers(saved?.draft ?? DEFAULT_DRAFT, todayInRomeIso()),
  );
  const [step, setStep] = useState<StepId>(saved?.step ?? "relationship");
  const [showPhoneCallback, setShowPhoneCallback] = useState(false);
  const [returnToSummary, setReturnToSummary] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [submitErrorStep, setSubmitErrorStep] = useState<StepId | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitted, setSubmitted] = useState<CareRequestCreated | null>(null);

  const hasMountedStepFocusRef = useRef(false);
  const submitLockRef = useRef(false);
  const stepHeadingRef = useRef<HTMLHeadingElement>(null);
  const confirmationHeadingRef = useRef<HTMLHeadingElement>(null);
  const firstInputRef = useRef<HTMLInputElement>(null);
  const secondInputRef = useRef<HTMLInputElement>(null);
  const thirdInputRef = useRef<HTMLInputElement>(null);
  const fourthInputRef = useRef<HTMLInputElement>(null);
  const textAreaRef = useRef<HTMLTextAreaElement>(null);
  const errorAlertRef = useRef<HTMLDivElement>(null);

  const activeSteps = getActiveSteps(draft);
  const currentStepIndex = Math.max(0, activeSteps.indexOf(step));
  const totalSteps = activeSteps.length;
  const todayIso = todayInRomeIso();

  // Persist draft and current step on every change.
  useEffect(() => {
    if (submitted) return;
    saveFamilyDraft({ version: 1, step, draft });
  }, [draft, step, submitted]);

  // Move focus to the new question heading when switching steps (not on initial load).
  useEffect(() => {
    if (!hasMountedStepFocusRef.current) {
      hasMountedStepFocusRef.current = true;
      return;
    }
    if (submitted) {
      confirmationHeadingRef.current?.focus();
      return;
    }
    if (!showPhoneCallback) {
      stepHeadingRef.current?.focus();
    }
  }, [step, showPhoneCallback, submitted]);

  function updateDraft<K extends keyof FamilyFormDraft>(key: K, value: FamilyFormDraft[K]) {
    setDraft((prev) => {
      const next = { ...prev, [key]: value };
      return key === "careType"
        ? { ...next, ...timesForCareType(next.careType, prev.startTime, prev.endTime) }
        : next;
    });
    setErrors((prev) => {
      if (!Object.hasOwn(prev, key)) return prev;
      const next = { ...prev };
      delete next[key];
      return next;
    });
    if (submitError) {
      setSubmitError(null);
      setSubmitErrorStep(null);
    }
  }

  function clearFieldError(fieldKey: string) {
    setErrors((prev) => {
      if (!Object.hasOwn(prev, fieldKey)) return prev;
      const next = { ...prev };
      delete next[fieldKey];
      return next;
    });
  }

  function toggleNeed(need: FunctionalNeed) {
    setDraft((prev) => {
      const exists = prev.functionalNeeds.includes(need);
      return {
        ...prev,
        functionalNeeds: exists
          ? prev.functionalNeeds.filter((item) => item !== need)
          : [...prev.functionalNeeds, need],
      };
    });
    clearFieldError("functionalNeeds");
  }

  function toggleWeekday(day: number) {
    setDraft((prev) => {
      const exists = prev.weekdays.includes(day);
      const nextDays = exists
        ? prev.weekdays.filter((item) => item !== day)
        : [...prev.weekdays, day].sort((a, b) => a - b);
      return { ...prev, weekdays: nextDays };
    });
    clearFieldError("weekdays");
  }

  function toggleLanguage(code: string) {
    setDraft((prev) => {
      const exists = prev.languages.includes(code);
      return {
        ...prev,
        languages: exists
          ? prev.languages.filter((item) => item !== code)
          : [...prev.languages, code],
      };
    });
    clearFieldError("languages");
  }

  function toggleDiet(item: Diet) {
    setDraft((prev) => {
      const exists = prev.diet.includes(item);
      return {
        ...prev,
        diet: exists ? prev.diet.filter((d) => d !== item) : [...prev.diet, item],
      };
    });
  }

  function focusFirstError(stepErrors: Record<string, string>) {
    const keys = Object.keys(stepErrors);
    if (keys.length === 0) return;
    const firstKey = keys[0];

    if (firstKey === "startTime" || firstKey === "endTime") {
      const id = firstKey === "startTime" ? "schedule-start-time" : "schedule-end-time";
      document.getElementById(id)?.focus();
      return;
    }
    if (
      firstKey === "recipientFirstName" ||
      firstKey === "municipality" ||
      firstKey === "periodStart" ||
      firstKey === "requesterFirstName" ||
      firstKey === "consentHealthData"
    ) {
      firstInputRef.current?.focus();
      return;
    }
    if (
      firstKey === "recipientBirthYear" ||
      firstKey === "periodEnd" ||
      firstKey === "requesterLastName"
    ) {
      secondInputRef.current?.focus();
      return;
    }
    if (firstKey === "requesterEmail") {
      thirdInputRef.current?.focus();
      return;
    }
    if (firstKey === "requesterPhone") {
      fourthInputRef.current?.focus();
      return;
    }
    if (
      firstKey === "cookingHabits" ||
      firstKey === "religiousPracticesToRespect" ||
      firstKey === "freeText"
    ) {
      textAreaRef.current?.focus();
      return;
    }
    errorAlertRef.current?.focus();
  }

  function handleNext(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const stepErrors = validateStep(step, draft, todayIso);
    setErrors(stepErrors);

    if (Object.keys(stepErrors).length > 0) {
      window.setTimeout(() => focusFirstError(stepErrors), 0);
      return;
    }

    const stepsForDraft = getActiveSteps(draft);

    if (returnToSummary) {
      // If user edited careType to live_in and hasn't answered private_room yet, ask it first.
      if (
        step === "care_type" &&
        draft.careType === "live_in" &&
        draft.privateRoomAvailable === null
      ) {
        setStep("private_room");
        return;
      }
      // The suggested hours follow the care type: show them again before the summary.
      if (step === "care_type" && draft.careType !== "live_in") {
        setStep("schedule");
        return;
      }
      setReturnToSummary(false);
      setStep("summary");
      return;
    }

    const idx = stepsForDraft.indexOf(step);
    const nextStep = stepsForDraft[idx + 1];
    if (nextStep) {
      setStep(nextStep);
    }
  }

  function handleBack() {
    setErrors({});
    setSubmitError(null);
    setSubmitErrorStep(null);

    if (returnToSummary) {
      setReturnToSummary(false);
      setStep("summary");
      return;
    }

    const idx = activeSteps.indexOf(step);
    if (idx > 0) {
      setStep(activeSteps[idx - 1]);
    }
  }

  function handleEditFromSummary(targetStep: StepId) {
    setErrors({});
    setSubmitError(null);
    setSubmitErrorStep(null);
    setReturnToSummary(true);
    setStep(targetStep);
  }

  function handleSavePhoneCallback(firstName: string, phone: string) {
    setDraft((prev) => ({
      ...prev,
      requesterFirstName: firstName,
      requesterPhone: phone,
      prefersPhoneCall: true,
    }));
    setShowPhoneCallback(false);
  }

  async function handleFinalSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitLockRef.current || isSubmitting) return;

    setSubmitError(null);
    setSubmitErrorStep(null);

    const firstInvalid = findFirstInvalidStep(draft, todayIso);
    if (firstInvalid !== null) {
      const invalidErrors = validateStep(firstInvalid, draft, todayIso);
      setReturnToSummary(true);
      setStep(firstInvalid);
      setErrors(invalidErrors);
      return;
    }

    let payload;
    try {
      payload = buildCareRequestPayload(draft, todayIso);
    } catch {
      setSubmitError("Alcuni dati non sono completi. Controlla le tue risposte e riprova.");
      return;
    }

    submitLockRef.current = true;
    setIsSubmitting(true);
    try {
      const created = unwrap(
        await api.POST("/family/requests", {
          body: payload,
        }),
      );
      clearFamilyDraft();
      setSubmitted(created);
    } catch (err: unknown) {
      const apiError = toApiError(err);
      setSubmitError(apiError.message);
      const fieldErrors = extractFieldErrors(apiError);
      const firstField = Object.keys(fieldErrors)[0];
      if (firstField) {
        const mappedStep = mapApiFieldToStep(firstField);
        if (mappedStep) {
          setSubmitErrorStep(mappedStep);
        }
      }
      window.setTimeout(() => errorAlertRef.current?.focus(), 0);
    } finally {
      submitLockRef.current = false;
      setIsSubmitting(false);
    }
  }

  function handleStartNewRequest() {
    clearFamilyDraft();
    setDraft(withSuggestedAnswers(DEFAULT_DRAFT, todayIso));
    setStep("relationship");
    setReturnToSummary(false);
    setErrors({});
    setSubmitError(null);
    setSubmitErrorStep(null);
    setSubmitted(null);
  }

  if (submitted) {
    return (
      <div className="flex flex-col gap-6">
        <Card className="border-2 border-brand bg-card shadow-sm">
          <CardContent className="flex flex-col gap-6 p-6 sm:p-8">
            <div className="flex items-start gap-3">
              <CheckCircle2 className="mt-1 size-8 shrink-0 text-brand" aria-hidden="true" />
              <div className="flex flex-col gap-2">
                <h2
                  ref={confirmationHeadingRef}
                  tabIndex={-1}
                  className="text-2xl font-bold text-foreground outline-none"
                >
                  Richiesta inviata
                </h2>
                <p className="text-lg leading-relaxed text-foreground">{submitted.message_it}</p>
              </div>
            </div>

            <div className="rounded-xl border border-border bg-muted/40 p-4 text-base text-foreground">
              <p className="font-bold">Cosa succede adesso?</p>
              <ol className="mt-2 list-decimal space-y-1.5 pl-5 leading-relaxed">
                <li>Controlla la tua email: troverai il link personale per seguire lo stato.</li>
                <li>
                  Un operatore ti contatterà per confermare il consenso e verificare le esigenze.
                </li>
                <li>Riceverai proposte controllate da una persona, non in automatico.</li>
              </ol>
            </div>

            <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap">
              <Button asChild className="min-h-14 px-6 text-lg font-bold">
                <Link href="/richiesta/stato">Vai alla pagina di stato</Link>
              </Button>
              <Button
                type="button"
                variant="outline"
                onClick={handleStartNewRequest}
                className="min-h-14 px-6 text-lg font-bold"
              >
                Invia una nuova richiesta
              </Button>
              <Button asChild variant="ghost" className="min-h-14 px-6 text-lg font-bold">
                <Link href="/">Torna alla home</Link>
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      {/* Always-visible toolbar with progress and "Preferisco essere chiamato" button */}
      <div className="flex flex-col gap-4 rounded-2xl border border-border bg-card p-4 shadow-xs sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-col gap-1">
            <p className="text-base font-bold text-foreground" aria-live="polite">
              {showPhoneCallback
                ? "Preferenza di ricontatto telefonico"
                : step === "summary"
                  ? `Riepilogo finale (${totalSteps} di ${totalSteps})`
                  : `Domanda ${currentStepIndex + 1} di ${totalSteps}`}
            </p>
            <p className="text-base text-muted-foreground">
              Le risposte restano salvate anche se ricarichi la pagina.
            </p>
          </div>

          {!showPhoneCallback && (
            <Button
              type="button"
              variant="outline"
              onClick={() => {
                setErrors({});
                setShowPhoneCallback(true);
              }}
              className="min-h-12 border-2 border-brand px-4 text-base font-bold text-brand hover:bg-accent hover:text-brand"
            >
              <Phone className="size-5" aria-hidden="true" />
              Preferisco essere chiamato
            </Button>
          )}
        </div>

        <progress
          value={currentStepIndex + 1}
          max={totalSteps}
          aria-label="Avanzamento del questionario"
          className="h-3 w-full overflow-hidden rounded-full [&::-moz-progress-bar]:bg-brand [&::-webkit-progress-bar]:bg-muted [&::-webkit-progress-value]:bg-brand"
        />

        {draft.prefersPhoneCall && !showPhoneCallback && (
          <div
            role="note"
            aria-label="Richiesta non ancora inviata"
            className="flex items-start gap-2.5 rounded-xl border border-amber-700/40 bg-amber-50 px-4 py-3 text-base text-foreground"
          >
            <Info className="mt-0.5 size-5 shrink-0 text-amber-800" aria-hidden="true" />
            <p className="leading-snug">
              <strong>Preferenza telefonica salvata</strong> (
              {draft.requesterPhone || "numero da inserire"}). La richiesta{" "}
              <strong>non è ancora stata inviata</strong>: completa le altre domande per inviarla.
            </p>
          </div>
        )}
      </div>

      {/* Main single-question card */}
      <Card className="border-2 border-border bg-card shadow-sm">
        <CardContent className="p-6 sm:p-8">
          {showPhoneCallback ? (
            <PhoneCallbackScreen
              initialFirstName={draft.requesterFirstName}
              initialPhone={draft.requesterPhone}
              onSave={handleSavePhoneCallback}
              onCancel={() => setShowPhoneCallback(false)}
            />
          ) : step === "summary" ? (
            <form onSubmit={handleFinalSubmit} noValidate className="flex flex-col gap-6">
              <div className="flex flex-col gap-2">
                <h2
                  ref={stepHeadingRef}
                  tabIndex={-1}
                  className="text-2xl font-bold leading-snug text-foreground outline-none"
                >
                  Controlla le tue risposte prima di inviare
                </h2>
                <p className="text-base text-muted-foreground">
                  Puoi modificare qualsiasi risposta senza perdere i dati già inseriti.
                </p>
              </div>

              {submitError && (
                <div
                  ref={errorAlertRef}
                  tabIndex={-1}
                  role="alert"
                  className="flex flex-col gap-3 rounded-xl border-2 border-red-800/40 bg-red-50 p-4 text-base text-red-900 outline-none"
                >
                  <p className="font-bold">{submitError}</p>
                  {submitErrorStep && (
                    <div>
                      <Button
                        type="button"
                        variant="outline"
                        onClick={() => handleEditFromSummary(submitErrorStep)}
                        className="min-h-12 border-red-800/50 bg-white px-4 text-base font-bold text-red-900 hover:bg-red-100"
                      >
                        Correggi: {STEP_SUMMARY_TITLE[submitErrorStep]}
                      </Button>
                    </div>
                  )}
                </div>
              )}

              <dl className="divide-y divide-border rounded-xl border border-border">
                {activeSteps
                  .filter((id) => id !== "summary")
                  .map((stepId) => (
                    <div key={stepId} className="grid gap-x-4 gap-y-1 p-4 sm:grid-cols-[1fr_auto]">
                      <dt className="text-base font-bold text-foreground">
                        {STEP_SUMMARY_TITLE[stepId]}
                      </dt>
                      <dd className="text-base leading-relaxed text-muted-foreground">
                        {renderSummaryValue(stepId, draft)}
                      </dd>
                      <dd className="mt-2 sm:col-start-2 sm:row-span-2 sm:row-start-1 sm:mt-0">
                        <Button
                          type="button"
                          variant="outline"
                          onClick={() => handleEditFromSummary(stepId)}
                          className="min-h-12 px-4 text-base font-bold"
                        >
                          <Pencil className="size-4" aria-hidden="true" />
                          Modifica
                          <span className="sr-only">: {STEP_SUMMARY_TITLE[stepId]}</span>
                        </Button>
                      </dd>
                    </div>
                  ))}
              </dl>

              <div className="flex flex-col gap-3 pt-2 sm:flex-row-reverse sm:justify-between">
                <Button
                  type="submit"
                  disabled={isSubmitting}
                  className="min-h-14 px-8 text-lg font-bold"
                >
                  <Send className="size-5" aria-hidden="true" />
                  {isSubmitting ? "Invio in corso..." : "Invia richiesta"}
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  onClick={handleBack}
                  disabled={isSubmitting}
                  className="min-h-14 px-6 text-lg font-bold"
                >
                  <ArrowLeft className="size-5" aria-hidden="true" />
                  Indietro
                </Button>
              </div>
            </form>
          ) : (
            <form onSubmit={handleNext} noValidate className="flex flex-col gap-6">
              {renderQuestionStep({
                step,
                draft,
                errors,
                todayIso,
                stepHeadingRef,
                firstInputRef,
                secondInputRef,
                thirdInputRef,
                fourthInputRef,
                textAreaRef,
                errorAlertRef,
                updateDraft,
                toggleNeed,
                toggleWeekday,
                toggleLanguage,
                toggleDiet,
                clearFieldError,
              })}

              <div className="flex flex-col gap-3 border-t border-border pt-5 sm:flex-row-reverse sm:justify-between">
                <Button type="submit" className="min-h-14 px-8 text-lg font-bold">
                  {returnToSummary ? "Salva e torna al riepilogo" : "Avanti"}
                  <ArrowRight className="size-5" aria-hidden="true" />
                </Button>
                {(currentStepIndex > 0 || returnToSummary) && (
                  <Button
                    type="button"
                    variant="outline"
                    onClick={handleBack}
                    className="min-h-14 px-6 text-lg font-bold"
                  >
                    <ArrowLeft className="size-5" aria-hidden="true" />
                    {returnToSummary ? "Torna al riepilogo" : "Indietro"}
                  </Button>
                )}
              </div>
            </form>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

interface RenderStepParams {
  step: Exclude<StepId, "summary">;
  draft: FamilyFormDraft;
  errors: Record<string, string>;
  todayIso: string;
  stepHeadingRef: React.RefObject<HTMLHeadingElement | null>;
  firstInputRef: React.RefObject<HTMLInputElement | null>;
  secondInputRef: React.RefObject<HTMLInputElement | null>;
  thirdInputRef: React.RefObject<HTMLInputElement | null>;
  fourthInputRef: React.RefObject<HTMLInputElement | null>;
  textAreaRef: React.RefObject<HTMLTextAreaElement | null>;
  errorAlertRef: React.RefObject<HTMLDivElement | null>;
  updateDraft: <K extends keyof FamilyFormDraft>(key: K, value: FamilyFormDraft[K]) => void;
  toggleNeed: (need: FunctionalNeed) => void;
  toggleWeekday: (day: number) => void;
  toggleLanguage: (code: string) => void;
  toggleDiet: (diet: Diet) => void;
  clearFieldError: (key: string) => void;
}

function renderQuestionStep({
  step,
  draft,
  errors,
  todayIso,
  stepHeadingRef,
  firstInputRef,
  secondInputRef,
  thirdInputRef,
  fourthInputRef,
  textAreaRef,
  errorAlertRef,
  updateDraft,
  toggleNeed,
  toggleWeekday,
  toggleLanguage,
  toggleDiet,
  clearFieldError,
}: RenderStepParams) {
  switch (step) {
    case "relationship":
      return (
        <fieldset className="m-0 flex flex-col gap-4 border-0 p-0">
          <legend className="mb-2 w-full">
            <h2
              ref={stepHeadingRef}
              tabIndex={-1}
              className="text-2xl font-bold leading-snug text-foreground outline-none"
            >
              Per chi cerchi assistenza?
            </h2>
          </legend>
          <p className="text-base text-muted-foreground">Scegli l&apos;opzione che ti descrive.</p>

          {errors.relationship && (
            <div
              ref={errorAlertRef}
              tabIndex={-1}
              role="alert"
              className="rounded-xl border border-red-800/40 bg-red-50 px-4 py-3 text-base font-bold text-red-900 outline-none"
            >
              {errors.relationship}
            </div>
          )}

          <div className="flex flex-col gap-3">
            {RELATIONSHIP_OPTIONS.map((option) => {
              const id = `rel-${option.value}`;
              const checked = draft.relationship === option.value;
              return (
                <div key={option.value} className="relative">
                  <input
                    id={id}
                    type="radio"
                    name="relationship"
                    value={option.value}
                    checked={checked}
                    onChange={() => updateDraft("relationship", option.value)}
                    className="peer sr-only"
                  />
                  <label
                    htmlFor={id}
                    className={`flex min-h-14 cursor-pointer items-center justify-between gap-3 rounded-xl border-2 px-4 py-3.5 text-lg transition-colors peer-focus-visible:outline-3 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-brand motion-reduce:transition-none ${
                      checked
                        ? "border-brand bg-accent font-bold text-foreground"
                        : "border-input bg-card text-foreground hover:bg-muted/60"
                    }`}
                  >
                    <span>{option.label}</span>
                    <span
                      aria-hidden="true"
                      className={`flex size-6 shrink-0 items-center justify-center rounded-full border-2 ${
                        checked ? "border-brand bg-brand text-white" : "border-input bg-white"
                      }`}
                    >
                      {checked && <Check className="size-4" />}
                    </span>
                  </label>
                </div>
              );
            })}
          </div>
        </fieldset>
      );

    case "recipient_identity":
      return (
        <fieldset className="m-0 flex flex-col gap-5 border-0 p-0">
          <legend className="mb-1 w-full">
            <h2
              ref={stepHeadingRef}
              tabIndex={-1}
              className="text-2xl font-bold leading-snug text-foreground outline-none"
            >
              Come si chiama la persona da assistere e in che anno è nata?
            </h2>
          </legend>
          <p className="text-base text-muted-foreground">
            Basta il solo nome di battesimo e l&apos;anno di nascita.
          </p>

          <div className="flex flex-col gap-2">
            <Label htmlFor="recipient-first-name" className="text-lg font-bold text-foreground">
              Nome della persona assistita <span aria-hidden="true">*</span>
            </Label>
            <Input
              ref={firstInputRef}
              id="recipient-first-name"
              name="recipient_first_name"
              type="text"
              enterKeyHint="next"
              maxLength={MAX_NAME_LENGTH}
              required
              value={draft.recipientFirstName}
              onChange={(e) => updateDraft("recipientFirstName", e.target.value)}
              aria-invalid={errors.recipientFirstName ? "true" : "false"}
              aria-describedby={errors.recipientFirstName ? "recipient-name-error" : undefined}
              placeholder="Es. Anna"
              className="min-h-14 px-4 text-lg"
            />
            {errors.recipientFirstName && (
              <p
                id="recipient-name-error"
                role="alert"
                className="text-base font-medium text-red-800"
              >
                {errors.recipientFirstName}
              </p>
            )}
          </div>

          <div className="flex flex-col gap-2">
            <Label htmlFor="recipient-birth-year" className="text-lg font-bold text-foreground">
              Anno di nascita <span aria-hidden="true">*</span>
            </Label>
            <p id="birth-year-hint" className="text-base text-muted-foreground">
              Inserisci 4 cifre (tra il 1900 e il 2010), ad esempio 1942.
            </p>
            <Input
              ref={secondInputRef}
              id="recipient-birth-year"
              name="recipient_birth_year"
              type="text"
              inputMode="numeric"
              pattern="\d{4}"
              maxLength={4}
              enterKeyHint="done"
              required
              value={draft.recipientBirthYear}
              onChange={(e) => {
                const digitsOnly = e.target.value.replace(/\D/g, "").slice(0, 4);
                updateDraft("recipientBirthYear", digitsOnly);
              }}
              aria-invalid={errors.recipientBirthYear ? "true" : "false"}
              aria-describedby={
                errors.recipientBirthYear ? "birth-year-hint birth-year-error" : "birth-year-hint"
              }
              placeholder="1942"
              className="min-h-14 max-w-48 px-4 text-lg"
            />
            {errors.recipientBirthYear && (
              <p id="birth-year-error" role="alert" className="text-base font-medium text-red-800">
                {errors.recipientBirthYear}
              </p>
            )}
          </div>
        </fieldset>
      );

    case "municipality":
      return (
        <div className="flex flex-col gap-4">
          <h2
            ref={stepHeadingRef}
            tabIndex={-1}
            className="text-2xl font-bold leading-snug text-foreground outline-none"
          >
            <label htmlFor="municipality-input">Dove vive la persona assistita?</label>
          </h2>
          <p id="municipality-hint" className="text-base text-muted-foreground">
            Scrivi la via e il comune, poi scegli l&apos;indirizzo dall&apos;elenco. Serve a trovare
            badanti vicine: lo vedono solo i nostri operatori.
          </p>

          <AddressPicker
            inputId="municipality-input"
            inputRef={firstInputRef}
            value={{ municipality: draft.municipality, address: draft.address }}
            invalid={Boolean(errors.municipality)}
            errorId="municipality-error"
            hintId="municipality-hint"
            positionHint="Solo se adesso sei a casa della persona assistita."
            onChange={({ municipality, address }) => {
              updateDraft("municipality", municipality);
              updateDraft("address", address);
              clearFieldError("municipality");
            }}
            municipalityField={
              <MunicipalityCombobox
                inputId="municipality-input"
                inputRef={firstInputRef}
                selected={draft.municipality}
                error={errors.municipality}
                errorId="municipality-error"
                hintId="municipality-hint"
                onSelect={(municipality) => {
                  updateDraft("municipality", municipality);
                  updateDraft("address", null);
                  clearFieldError("municipality");
                }}
              />
            }
          />

          {errors.municipality && (
            <p id="municipality-error" role="alert" className="text-base font-medium text-red-800">
              {errors.municipality}
            </p>
          )}
        </div>
      );

    case "needs":
      return (
        <fieldset className="m-0 flex flex-col gap-4 border-0 p-0">
          <legend className="mb-1 w-full">
            <h2
              ref={stepHeadingRef}
              tabIndex={-1}
              className="text-2xl font-bold leading-snug text-foreground outline-none"
            >
              Di cosa ha bisogno nella vita di tutti i giorni?
            </h2>
          </legend>
          <p className="text-base text-muted-foreground">
            Puoi scegliere una o più opzioni. Ti chiediamo i bisogni pratici, non le diagnosi
            mediche.
          </p>

          {errors.functionalNeeds && (
            <div
              ref={errorAlertRef}
              tabIndex={-1}
              role="alert"
              className="rounded-xl border border-red-800/40 bg-red-50 px-4 py-3 text-base font-bold text-red-900 outline-none"
            >
              {errors.functionalNeeds}
            </div>
          )}

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {FUNCTIONAL_NEED_OPTIONS.map((need) => {
              const id = `need-${need.value}`;
              const checked = draft.functionalNeeds.includes(need.value);
              return (
                <div key={need.value} className="relative">
                  <input
                    id={id}
                    type="checkbox"
                    name="functional_needs"
                    value={need.value}
                    checked={checked}
                    onChange={() => toggleNeed(need.value)}
                    className="peer sr-only"
                  />
                  <label
                    htmlFor={id}
                    className={`flex min-h-20 cursor-pointer items-start gap-3 rounded-xl border-2 p-3 sm:p-4 transition-colors peer-focus-visible:outline-3 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-brand motion-reduce:transition-none ${
                      checked
                        ? "border-brand bg-accent text-foreground"
                        : "border-input bg-card text-foreground hover:bg-muted/60"
                    }`}
                  >
                    <span
                      className={`mt-0.5 hidden size-10 shrink-0 items-center justify-center rounded-lg sm:flex ${
                        checked ? "bg-brand text-white" : "bg-muted text-brand"
                      }`}
                    >
                      <NeedIcon name={need.icon} className="size-6" />
                    </span>
                    <span className="flex min-w-0 flex-1 flex-col gap-1 break-words">
                      <span className="text-lg font-bold leading-snug">{need.label}</span>
                      <span className="text-base leading-snug text-muted-foreground">
                        {need.description}
                      </span>
                    </span>
                    <span
                      aria-hidden="true"
                      className={`mt-1 flex size-6 shrink-0 items-center justify-center rounded border-2 ${
                        checked ? "border-brand bg-brand text-white" : "border-input bg-white"
                      }`}
                    >
                      {checked && <Check className="size-4" />}
                    </span>
                  </label>
                </div>
              );
            })}
          </div>
        </fieldset>
      );

    case "care_type":
      return (
        <fieldset className="m-0 flex flex-col gap-4 border-0 p-0">
          <legend className="mb-1 w-full">
            <h2
              ref={stepHeadingRef}
              tabIndex={-1}
              className="text-2xl font-bold leading-snug text-foreground outline-none"
            >
              Che tipo di presenza serve?
            </h2>
          </legend>
          <p className="text-base text-muted-foreground">Scegli la formula più adatta.</p>

          {errors.careType && (
            <div
              ref={errorAlertRef}
              tabIndex={-1}
              role="alert"
              className="rounded-xl border border-red-800/40 bg-red-50 px-4 py-3 text-base font-bold text-red-900 outline-none"
            >
              {errors.careType}
            </div>
          )}

          <div className="flex flex-col gap-3">
            {CARE_TYPE_OPTIONS.map((option) => {
              const id = `care-type-${option.value}`;
              const checked = draft.careType === option.value;
              return (
                <div key={option.value} className="relative">
                  <input
                    id={id}
                    type="radio"
                    name="care_type"
                    value={option.value}
                    checked={checked}
                    onChange={() => updateDraft("careType", option.value)}
                    className="peer sr-only"
                  />
                  <label
                    htmlFor={id}
                    className={`flex min-h-16 cursor-pointer items-center justify-between gap-3 rounded-xl border-2 px-4 py-4 transition-colors peer-focus-visible:outline-3 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-brand motion-reduce:transition-none ${
                      checked
                        ? "border-brand bg-accent text-foreground"
                        : "border-input bg-card text-foreground hover:bg-muted/60"
                    }`}
                  >
                    <span className="flex flex-col gap-1">
                      <span className="text-lg font-bold">{option.label}</span>
                      {option.description && (
                        <span className="text-base text-muted-foreground">
                          {option.description}
                        </span>
                      )}
                    </span>
                    <span
                      aria-hidden="true"
                      className={`flex size-6 shrink-0 items-center justify-center rounded-full border-2 ${
                        checked ? "border-brand bg-brand text-white" : "border-input bg-white"
                      }`}
                    >
                      {checked && <Check className="size-4" />}
                    </span>
                  </label>
                </div>
              );
            })}
          </div>
        </fieldset>
      );

    case "schedule": {
      const isLiveIn = draft.careType === "live_in";
      return (
        <fieldset className="m-0 flex flex-col gap-5 border-0 p-0">
          <legend className="mb-1 w-full">
            <h2
              ref={stepHeadingRef}
              tabIndex={-1}
              className="text-2xl font-bold leading-snug text-foreground outline-none"
            >
              {isLiveIn ? "In quali giorni serve la presenza?" : "In quali giorni e orari?"}
            </h2>
          </legend>
          <p className="text-base text-muted-foreground">
            {isLiveIn
              ? "Seleziona i giorni della settimana in cui serve la convivenza (es. dal lunedì al sabato). Per la convivenza non serve indicare un orario di fine."
              : "Seleziona i giorni della settimana. Gli orari sono già inseriti: cambiali solo se ne servono altri."}
          </p>

          {errors.weekdays && (
            <div
              ref={errorAlertRef}
              tabIndex={-1}
              role="alert"
              className="rounded-xl border border-red-800/40 bg-red-50 px-4 py-3 text-base font-bold text-red-900 outline-none"
            >
              {errors.weekdays}
            </div>
          )}

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {WEEKDAY_OPTIONS.map((day) => {
              const id = `weekday-${day.value}`;
              const checked = draft.weekdays.includes(day.value);
              return (
                <div key={day.value} className="relative">
                  <input
                    id={id}
                    type="checkbox"
                    name="weekdays"
                    value={day.value}
                    checked={checked}
                    onChange={() => toggleWeekday(day.value)}
                    className="peer sr-only"
                  />
                  <label
                    htmlFor={id}
                    className={`flex min-h-14 cursor-pointer items-center justify-between gap-2 rounded-xl border-2 px-3.5 py-3 text-base transition-colors peer-focus-visible:outline-3 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-brand motion-reduce:transition-none ${
                      checked
                        ? "border-brand bg-accent font-bold text-foreground"
                        : "border-input bg-card text-foreground hover:bg-muted/60"
                    }`}
                  >
                    <span>{day.label}</span>
                    <span
                      aria-hidden="true"
                      className={`flex size-5 shrink-0 items-center justify-center rounded border-2 ${
                        checked ? "border-brand bg-brand text-white" : "border-input bg-white"
                      }`}
                    >
                      {checked && <Check className="size-3.5" />}
                    </span>
                  </label>
                </div>
              );
            })}
          </div>

          {!isLiveIn && (
            <div className="flex flex-col gap-4 pt-2">
              <div className="grid gap-4 sm:grid-cols-2">
                <TimeSelect
                  id="schedule-start-time"
                  name="start_time"
                  label="Orario di inizio"
                  value={draft.startTime}
                  error={errors.startTime}
                  onChange={(value) => updateDraft("startTime", value)}
                />
                <TimeSelect
                  id="schedule-end-time"
                  name="end_time"
                  label="Orario di fine"
                  value={draft.endTime}
                  error={errors.endTime}
                  onChange={(value) => updateDraft("endTime", value)}
                />
              </div>
              <p aria-live="polite" className="text-lg font-bold text-foreground">
                {describeTimes(draft.careType, draft.startTime, draft.endTime)}
              </p>
            </div>
          )}
        </fieldset>
      );
    }

    case "period":
      return (
        <fieldset className="m-0 flex flex-col gap-5 border-0 p-0">
          <legend className="mb-1 w-full">
            <h2
              ref={stepHeadingRef}
              tabIndex={-1}
              className="text-2xl font-bold leading-snug text-foreground outline-none"
            >
              Da quando serve assistenza e per quanto tempo?
            </h2>
          </legend>
          <p className="text-base text-muted-foreground">
            Abbiamo inserito la data di oggi: cambiala se l&apos;assistenza inizia più avanti. La
            data di fine è facoltativa: se non la conosci, vai avanti.
          </p>

          <div className="grid gap-5 sm:grid-cols-2">
            <div className="flex flex-col gap-2">
              <Label htmlFor="period-start" className="text-lg font-bold text-foreground">
                Data di inizio <span aria-hidden="true">*</span>
              </Label>
              <Input
                ref={firstInputRef}
                id="period-start"
                name="period_start"
                type="date"
                min={todayIso}
                required
                value={draft.periodStart}
                onChange={(e) => updateDraft("periodStart", e.target.value)}
                aria-invalid={errors.periodStart ? "true" : "false"}
                aria-describedby={errors.periodStart ? "period-start-error" : undefined}
                className="min-h-14 px-4 text-lg"
              />
              {errors.periodStart && (
                <p
                  id="period-start-error"
                  role="alert"
                  className="text-base font-medium text-red-800"
                >
                  {errors.periodStart}
                </p>
              )}
            </div>

            <div className="flex flex-col gap-2">
              <Label htmlFor="period-end" className="text-lg font-bold text-foreground">
                Data di fine (facoltativa)
              </Label>
              <Input
                ref={secondInputRef}
                id="period-end"
                name="period_end"
                type="date"
                min={draft.periodStart || todayIso}
                value={draft.periodEnd}
                onChange={(e) => updateDraft("periodEnd", e.target.value)}
                aria-invalid={errors.periodEnd ? "true" : "false"}
                aria-describedby={errors.periodEnd ? "period-end-error" : undefined}
                className="min-h-14 px-4 text-lg"
              />
              {errors.periodEnd && (
                <p
                  id="period-end-error"
                  role="alert"
                  className="text-base font-medium text-red-800"
                >
                  {errors.periodEnd}
                </p>
              )}
            </div>
          </div>
        </fieldset>
      );

    case "private_room":
      return (
        <fieldset className="m-0 flex flex-col gap-4 border-0 p-0">
          <legend className="mb-1 w-full">
            <h2
              ref={stepHeadingRef}
              tabIndex={-1}
              className="text-2xl font-bold leading-snug text-foreground outline-none"
            >
              C&apos;è una stanza privata per la badante?
            </h2>
          </legend>
          <p className="text-base text-muted-foreground">
            Per l&apos;assistenza in convivenza è importante sapere se è disponibile una camera
            dedicata.
          </p>

          {errors.privateRoomAvailable && (
            <div
              ref={errorAlertRef}
              tabIndex={-1}
              role="alert"
              className="rounded-xl border border-red-800/40 bg-red-50 px-4 py-3 text-base font-bold text-red-900 outline-none"
            >
              {errors.privateRoomAvailable}
            </div>
          )}

          <div className="grid gap-3 sm:grid-cols-2">
            {[
              { value: true, id: "room-yes", label: "Sì, c'è una stanza privata" },
              { value: false, id: "room-no", label: "No, al momento non c'è" },
            ].map((option) => {
              const checked = draft.privateRoomAvailable === option.value;
              return (
                <div key={option.id} className="relative">
                  <input
                    id={option.id}
                    type="radio"
                    name="private_room_available"
                    value={String(option.value)}
                    checked={checked}
                    onChange={() => updateDraft("privateRoomAvailable", option.value)}
                    className="peer sr-only"
                  />
                  <label
                    htmlFor={option.id}
                    className={`flex min-h-16 cursor-pointer items-center justify-between gap-3 rounded-xl border-2 px-4 py-4 text-lg transition-colors peer-focus-visible:outline-3 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-brand motion-reduce:transition-none ${
                      checked
                        ? "border-brand bg-accent font-bold text-foreground"
                        : "border-input bg-card text-foreground hover:bg-muted/60"
                    }`}
                  >
                    <span>{option.label}</span>
                    <span
                      aria-hidden="true"
                      className={`flex size-6 shrink-0 items-center justify-center rounded-full border-2 ${
                        checked ? "border-brand bg-brand text-white" : "border-input bg-white"
                      }`}
                    >
                      {checked && <Check className="size-4" />}
                    </span>
                  </label>
                </div>
              );
            })}
          </div>
        </fieldset>
      );

    case "languages":
      return (
        <fieldset className="m-0 flex flex-col gap-4 border-0 p-0">
          <legend className="mb-1 w-full">
            <h2
              ref={stepHeadingRef}
              tabIndex={-1}
              className="text-2xl font-bold leading-snug text-foreground outline-none"
            >
              Quali lingue parla la persona assistita?
            </h2>
          </legend>
          <p className="text-base text-muted-foreground">
            Seleziona almeno una lingua per facilitare la comunicazione quotidiana.
          </p>

          {errors.languages && (
            <div
              ref={errorAlertRef}
              tabIndex={-1}
              role="alert"
              className="rounded-xl border border-red-800/40 bg-red-50 px-4 py-3 text-base font-bold text-red-900 outline-none"
            >
              {errors.languages}
            </div>
          )}

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            {LANGUAGE_OPTIONS.map((lang) => {
              const id = `lang-${lang.value}`;
              const checked = draft.languages.includes(lang.value);
              return (
                <div key={lang.value} className="relative">
                  <input
                    id={id}
                    type="checkbox"
                    name="languages"
                    value={lang.value}
                    checked={checked}
                    onChange={() => toggleLanguage(lang.value)}
                    className="peer sr-only"
                  />
                  <label
                    htmlFor={id}
                    className={`flex min-h-14 cursor-pointer items-center justify-between gap-2 rounded-xl border-2 px-4 py-3 text-base transition-colors peer-focus-visible:outline-3 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-brand motion-reduce:transition-none ${
                      checked
                        ? "border-brand bg-accent font-bold text-foreground"
                        : "border-input bg-card text-foreground hover:bg-muted/60"
                    }`}
                  >
                    <span>{lang.label}</span>
                    <span
                      aria-hidden="true"
                      className={`flex size-5 shrink-0 items-center justify-center rounded border-2 ${
                        checked ? "border-brand bg-brand text-white" : "border-input bg-white"
                      }`}
                    >
                      {checked && <Check className="size-3.5" />}
                    </span>
                  </label>
                </div>
              );
            })}
          </div>
        </fieldset>
      );

    case "diet_cooking":
      return (
        <fieldset className="m-0 flex flex-col gap-5 border-0 p-0">
          <legend className="mb-1 w-full">
            <h2
              ref={stepHeadingRef}
              tabIndex={-1}
              className="text-2xl font-bold leading-snug text-foreground outline-none"
            >
              Ci sono abitudini a tavola o una dieta particolare?
            </h2>
          </legend>
          <p className="text-base text-muted-foreground">
            Questa domanda è facoltativa. Puoi selezionare una o più esigenze alimentari o scrivere
            le preferenze in cucina.
          </p>

          <div className="grid gap-3 sm:grid-cols-2">
            {DIET_OPTIONS.map((item) => {
              const id = `diet-${item.value}`;
              const checked = draft.diet.includes(item.value);
              return (
                <div key={item.value} className="relative">
                  <input
                    id={id}
                    type="checkbox"
                    name="diet"
                    value={item.value}
                    checked={checked}
                    onChange={() => toggleDiet(item.value)}
                    className="peer sr-only"
                  />
                  <label
                    htmlFor={id}
                    className={`flex min-h-14 cursor-pointer items-center justify-between gap-3 rounded-xl border-2 px-4 py-3 text-base transition-colors peer-focus-visible:outline-3 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-brand motion-reduce:transition-none ${
                      checked
                        ? "border-brand bg-accent font-bold text-foreground"
                        : "border-input bg-card text-foreground hover:bg-muted/60"
                    }`}
                  >
                    <span>{item.label}</span>
                    <span
                      aria-hidden="true"
                      className={`flex size-5 shrink-0 items-center justify-center rounded border-2 ${
                        checked ? "border-brand bg-brand text-white" : "border-input bg-white"
                      }`}
                    >
                      {checked && <Check className="size-3.5" />}
                    </span>
                  </label>
                </div>
              );
            })}
          </div>

          <div className="flex flex-col gap-2 pt-2">
            <Label htmlFor="cooking-habits" className="text-lg font-bold text-foreground">
              Abitudini in cucina (facoltativo)
            </Label>
            <p id="cooking-hint" className="text-base text-muted-foreground">
              Esempio: cucina semplice italiana, minestre la sera, molta verdura.
            </p>
            <textarea
              ref={textAreaRef}
              id="cooking-habits"
              name="cooking_habits"
              rows={3}
              maxLength={MAX_COOKING_LENGTH}
              value={draft.cookingHabits}
              onChange={(e) => updateDraft("cookingHabits", e.target.value)}
              aria-invalid={errors.cookingHabits ? "true" : "false"}
              aria-describedby={
                errors.cookingHabits ? "cooking-hint cooking-error" : "cooking-hint"
              }
              className="min-h-28 w-full rounded-xl border border-input bg-transparent px-4 py-3 text-lg text-foreground outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
            />
            <p className="text-base text-muted-foreground" aria-live="off">
              {draft.cookingHabits.length} / {MAX_COOKING_LENGTH} caratteri
            </p>
            {errors.cookingHabits && (
              <p id="cooking-error" role="alert" className="text-base font-medium text-red-800">
                {errors.cookingHabits}
              </p>
            )}
          </div>
        </fieldset>
      );

    case "religious_practices":
      return (
        <div className="flex flex-col gap-4">
          <h2
            ref={stepHeadingRef}
            tabIndex={-1}
            className="text-2xl font-bold leading-snug text-foreground outline-none"
          >
            <label htmlFor="religious-practices-input">
              Ci sono pratiche religiose della persona assistita da rispettare? (facoltativo)
            </label>
          </h2>
          <p id="religious-hint" className="text-base leading-relaxed text-muted-foreground">
            Non chiediamo la religione della badante, ma solo se ci sono abitudini della persona
            assistita da rispettare (es. accompagnamento a messa la domenica, momenti di preghiera,
            festività). Se non ci sono indicazioni, premi Avanti.
          </p>
          <textarea
            ref={textAreaRef}
            id="religious-practices-input"
            name="religious_practices_to_respect"
            rows={4}
            maxLength={MAX_RELIGIOUS_LENGTH}
            value={draft.religiousPracticesToRespect}
            onChange={(e) => updateDraft("religiousPracticesToRespect", e.target.value)}
            aria-invalid={errors.religiousPracticesToRespect ? "true" : "false"}
            aria-describedby={
              errors.religiousPracticesToRespect
                ? "religious-hint religious-error"
                : "religious-hint"
            }
            placeholder="Es. Va a messa la domenica mattina..."
            className="min-h-32 w-full rounded-xl border border-input bg-transparent px-4 py-3 text-lg text-foreground outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
          />
          <p className="text-base text-muted-foreground" aria-live="off">
            {draft.religiousPracticesToRespect.length} / {MAX_RELIGIOUS_LENGTH} caratteri
          </p>
          {errors.religiousPracticesToRespect && (
            <p id="religious-error" role="alert" className="text-base font-medium text-red-800">
              {errors.religiousPracticesToRespect}
            </p>
          )}
        </div>
      );

    case "pets":
      return renderYesNoStep({
        headingRef: stepHeadingRef,
        question: "Ci sono animali in casa?",
        description:
          "Sapere se in casa ci sono cani, gatti o altri animali ci aiuta a proporre persone a loro agio con gli animali.",
        name: "pets_at_home",
        yesLabel: "Sì, ci sono animali in casa",
        noLabel: "No, non ci sono animali",
        value: draft.petsAtHome,
        onChange: (val) => updateDraft("petsAtHome", val),
      });

    case "smoking":
      return renderYesNoStep({
        headingRef: stepHeadingRef,
        question: "È consentito fumare in casa?",
        description: "Indica se la persona assistita o la famiglia accetta una badante che fuma.",
        name: "smoking_ok",
        yesLabel: "Sì, non è un problema",
        noLabel: "No, preferiamo chi non fuma",
        value: draft.smokingOk,
        onChange: (val) => updateDraft("smokingOk", val),
      });

    case "driver":
      return renderYesNoStep({
        headingRef: stepHeadingRef,
        question: "Serve che la badante abbia la patente di guida?",
        description:
          "Scegli Sì solo se è necessario spostarsi in auto per visite, spesa o commissioni.",
        name: "needs_driver",
        yesLabel: "Sì, serve la patente",
        noLabel: "No, non serve la patente",
        value: draft.needsDriver,
        onChange: (val) => updateDraft("needsDriver", val),
      });

    case "intimate_care":
      return (
        <fieldset className="m-0 flex flex-col gap-4 border-0 p-0">
          <legend className="mb-1 w-full">
            <h2
              ref={stepHeadingRef}
              tabIndex={-1}
              className="text-2xl font-bold leading-snug text-foreground outline-none"
            >
              Hai una preferenza per la cura intima? (facoltativo)
            </h2>
          </legend>
          <p className="rounded-xl border border-border bg-muted/40 p-4 text-base leading-relaxed text-foreground">
            <strong>Perché lo chiediamo:</strong> alcune persone anziane si sentono più a proprio
            agio con una donna o un uomo durante l&apos;igiene personale. Questa preferenza è
            facoltativa e serve solo a migliorare il benessere della persona assistita.
          </p>

          <div className="flex flex-col gap-3">
            {INTIMATE_CARE_OPTIONS.map((option) => {
              const id = `intimate-${option.value ?? "none"}`;
              const checked = draft.intimateCareGenderPreference === option.value;
              return (
                <div key={id} className="relative">
                  <input
                    id={id}
                    type="radio"
                    name="intimate_care_gender_preference"
                    value={option.value ?? ""}
                    checked={checked}
                    onChange={() => updateDraft("intimateCareGenderPreference", option.value)}
                    className="peer sr-only"
                  />
                  <label
                    htmlFor={id}
                    className={`flex min-h-14 cursor-pointer items-center justify-between gap-3 rounded-xl border-2 px-4 py-3.5 text-lg transition-colors peer-focus-visible:outline-3 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-brand motion-reduce:transition-none ${
                      checked
                        ? "border-brand bg-accent font-bold text-foreground"
                        : "border-input bg-card text-foreground hover:bg-muted/60"
                    }`}
                  >
                    <span>{option.label}</span>
                    <span
                      aria-hidden="true"
                      className={`flex size-6 shrink-0 items-center justify-center rounded-full border-2 ${
                        checked ? "border-brand bg-brand text-white" : "border-input bg-white"
                      }`}
                    >
                      {checked && <Check className="size-4" />}
                    </span>
                  </label>
                </div>
              );
            })}
          </div>
        </fieldset>
      );

    case "free_text":
      return (
        <div className="flex flex-col gap-4">
          <h2
            ref={stepHeadingRef}
            tabIndex={-1}
            className="text-2xl font-bold leading-snug text-foreground outline-none"
          >
            <label htmlFor="free-text-input">Vuoi aggiungere qualcosa? (facoltativo)</label>
          </h2>
          <p id="free-text-hint" className="text-base leading-relaxed text-muted-foreground">
            Racconta pure le abitudini quotidiane, il carattere o piccoli dettagli utili. Non serve
            inserire diagnosi mediche o dati bancari.
          </p>
          <textarea
            ref={textAreaRef}
            id="free-text-input"
            name="free_text"
            rows={5}
            maxLength={MAX_FREE_TEXT_LENGTH}
            value={draft.freeText}
            onChange={(e) => updateDraft("freeText", e.target.value)}
            aria-invalid={errors.freeText ? "true" : "false"}
            aria-describedby={errors.freeText ? "free-text-hint free-text-error" : "free-text-hint"}
            placeholder="Es. Ama passeggiare al mattino e guardare il telegiornale dopo pranzo..."
            className="min-h-36 w-full rounded-xl border border-input bg-transparent px-4 py-3 text-lg text-foreground outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
          />
          <p className="text-base text-muted-foreground" aria-live="off">
            {draft.freeText.length} / {MAX_FREE_TEXT_LENGTH} caratteri
          </p>
          {errors.freeText && (
            <p id="free-text-error" role="alert" className="text-base font-medium text-red-800">
              {errors.freeText}
            </p>
          )}
        </div>
      );

    case "contact":
      return (
        <fieldset className="m-0 flex flex-col gap-5 border-0 p-0">
          <legend className="mb-1 w-full">
            <h2
              ref={stepHeadingRef}
              tabIndex={-1}
              className="text-2xl font-bold leading-snug text-foreground outline-none"
            >
              I tuoi dati di contatto
            </h2>
          </legend>
          <p className="text-base text-muted-foreground">
            Usiamo questi dati per inviarti il link personale via email e permettere
            all&apos;operatore di contattarti.
          </p>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="flex flex-col gap-2">
              <Label htmlFor="requester-first-name" className="text-lg font-bold text-foreground">
                Il tuo nome <span aria-hidden="true">*</span>
              </Label>
              <Input
                ref={firstInputRef}
                id="requester-first-name"
                name="requester_first_name"
                type="text"
                autoComplete="given-name"
                enterKeyHint="next"
                maxLength={MAX_NAME_LENGTH}
                required
                value={draft.requesterFirstName}
                onChange={(e) => updateDraft("requesterFirstName", e.target.value)}
                aria-invalid={errors.requesterFirstName ? "true" : "false"}
                aria-describedby={
                  errors.requesterFirstName ? "requester-first-name-error" : undefined
                }
                placeholder="Es. Giulia"
                className="min-h-14 px-4 text-lg"
              />
              {errors.requesterFirstName && (
                <p
                  id="requester-first-name-error"
                  role="alert"
                  className="text-base font-medium text-red-800"
                >
                  {errors.requesterFirstName}
                </p>
              )}
            </div>

            <div className="flex flex-col gap-2">
              <Label htmlFor="requester-last-name" className="text-lg font-bold text-foreground">
                Il tuo cognome <span aria-hidden="true">*</span>
              </Label>
              <Input
                ref={secondInputRef}
                id="requester-last-name"
                name="requester_last_name"
                type="text"
                autoComplete="family-name"
                enterKeyHint="next"
                maxLength={MAX_NAME_LENGTH}
                required
                value={draft.requesterLastName}
                onChange={(e) => updateDraft("requesterLastName", e.target.value)}
                aria-invalid={errors.requesterLastName ? "true" : "false"}
                aria-describedby={
                  errors.requesterLastName ? "requester-last-name-error" : undefined
                }
                placeholder="Es. Rossi"
                className="min-h-14 px-4 text-lg"
              />
              {errors.requesterLastName && (
                <p
                  id="requester-last-name-error"
                  role="alert"
                  className="text-base font-medium text-red-800"
                >
                  {errors.requesterLastName}
                </p>
              )}
            </div>
          </div>

          <div className="flex flex-col gap-2">
            <Label htmlFor="requester-email" className="text-lg font-bold text-foreground">
              La tua email <span aria-hidden="true">*</span>
            </Label>
            <p id="requester-email-hint" className="text-base text-muted-foreground">
              Ti invieremo qui il link personale per controllare lo stato della richiesta, senza
              password.
            </p>
            <Input
              ref={thirdInputRef}
              id="requester-email"
              name="requester_email"
              type="email"
              autoComplete="email"
              autoCapitalize="none"
              spellCheck={false}
              enterKeyHint="next"
              required
              value={draft.requesterEmail}
              onChange={(e) => updateDraft("requesterEmail", e.target.value)}
              aria-invalid={errors.requesterEmail ? "true" : "false"}
              aria-describedby={
                errors.requesterEmail
                  ? "requester-email-hint requester-email-error"
                  : "requester-email-hint"
              }
              placeholder="nome@esempio.org"
              className="min-h-14 px-4 text-lg"
            />
            {errors.requesterEmail && (
              <p
                id="requester-email-error"
                role="alert"
                className="text-base font-medium text-red-800"
              >
                {errors.requesterEmail}
              </p>
            )}
          </div>

          <div className="flex flex-col gap-2">
            <Label htmlFor="requester-phone" className="text-lg font-bold text-foreground">
              Numero di telefono{" "}
              {draft.prefersPhoneCall ? <span aria-hidden="true">*</span> : "(facoltativo)"}
            </Label>
            <p id="requester-phone-hint" className="text-base text-muted-foreground">
              Solo cifre e spazi (puoi aggiungere +39).
            </p>
            <Input
              ref={fourthInputRef}
              id="requester-phone"
              name="requester_phone"
              type="tel"
              inputMode="tel"
              autoComplete="tel"
              enterKeyHint="done"
              maxLength={20}
              required={draft.prefersPhoneCall}
              value={draft.requesterPhone}
              onChange={(e) => updateDraft("requesterPhone", e.target.value)}
              aria-invalid={errors.requesterPhone ? "true" : "false"}
              aria-describedby={
                errors.requesterPhone
                  ? "requester-phone-hint requester-phone-error"
                  : "requester-phone-hint"
              }
              placeholder="+39 000 1234567"
              className="min-h-14 px-4 text-lg"
            />
            {errors.requesterPhone && (
              <p
                id="requester-phone-error"
                role="alert"
                className="text-base font-medium text-red-800"
              >
                {errors.requesterPhone}
              </p>
            )}
          </div>

          <div className="relative pt-1">
            <input
              id="prefers-phone-call"
              type="checkbox"
              name="prefers_phone_call"
              checked={draft.prefersPhoneCall}
              onChange={(e) => updateDraft("prefersPhoneCall", e.target.checked)}
              className="peer sr-only"
            />
            <label
              htmlFor="prefers-phone-call"
              className={`flex min-h-14 cursor-pointer items-center gap-3 rounded-xl border-2 px-4 py-3 text-base transition-colors peer-focus-visible:outline-3 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-brand motion-reduce:transition-none ${
                draft.prefersPhoneCall
                  ? "border-brand bg-accent font-bold text-foreground"
                  : "border-input bg-card text-foreground hover:bg-muted/60"
              }`}
            >
              <span
                aria-hidden="true"
                className={`flex size-6 shrink-0 items-center justify-center rounded border-2 ${
                  draft.prefersPhoneCall
                    ? "border-brand bg-brand text-white"
                    : "border-input bg-white"
                }`}
              >
                {draft.prefersPhoneCall && <Check className="size-4" />}
              </span>
              <span>Preferisco essere chiamato al telefono dall&apos;operatore</span>
            </label>
          </div>
        </fieldset>
      );

    case "consent":
      return (
        <fieldset className="m-0 flex flex-col gap-5 border-0 p-0">
          <legend className="mb-1 w-full">
            <h2
              ref={stepHeadingRef}
              tabIndex={-1}
              className="text-2xl font-bold leading-snug text-foreground outline-none"
            >
              Consenso al trattamento dei dati sulla salute
            </h2>
          </legend>

          <div className="flex flex-col gap-3 rounded-xl border border-border bg-muted/40 p-5 text-base leading-relaxed text-foreground">
            <p>
              Le informazioni sui bisogni di assistenza della persona anziana possono riguardare la
              sua salute (art. 9 del Regolamento europeo GDPR).
            </p>
            <ul className="list-disc space-y-1.5 pl-5">
              <li>
                Raccogliamo solo i bisogni pratici necessari per cercare badanti adatte, mai
                diagnosi mediche.
              </li>
              <li>
                Un operatore umano controlla sempre ogni proposta prima di inviartela e confermerà
                con te questo consenso al primo contatto.
              </li>
              <li>
                Per confrontare la richiesta con le badanti disponibili usiamo anche un servizio di
                intelligenza artificiale, che non riceve nomi, indirizzi, email o numeri di
                telefono.
              </li>
              <li>
                I dati della richiesta non vengono ceduti a terzi per pubblicità e vengono
                cancellati dopo 12 mesi dalla chiusura.
              </li>
            </ul>
          </div>

          <div className="relative">
            <input
              ref={firstInputRef}
              id="consent-health-data"
              type="checkbox"
              name="consent_health_data"
              required
              checked={draft.consentHealthData}
              onChange={(e) => updateDraft("consentHealthData", e.target.checked)}
              aria-invalid={errors.consentHealthData ? "true" : "false"}
              aria-describedby={errors.consentHealthData ? "consent-error" : undefined}
              className="peer sr-only"
            />
            <label
              htmlFor="consent-health-data"
              className={`flex min-h-16 cursor-pointer items-start gap-3.5 rounded-xl border-2 p-4 text-lg transition-colors peer-focus-visible:outline-3 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-brand motion-reduce:transition-none ${
                draft.consentHealthData
                  ? "border-brand bg-accent font-bold text-foreground"
                  : "border-input bg-card text-foreground hover:bg-muted/60"
              }`}
            >
              <span
                aria-hidden="true"
                className={`mt-1 flex size-6 shrink-0 items-center justify-center rounded border-2 ${
                  draft.consentHealthData
                    ? "border-brand bg-brand text-white"
                    : "border-input bg-white"
                }`}
              >
                {draft.consentHealthData && <Check className="size-4" />}
              </span>
              <span className="leading-snug">
                Acconsento al trattamento dei dati relativi ai bisogni di assistenza descritti in
                questa richiesta, per trovare e propormi badanti adatte.{" "}
                <span aria-hidden="true">*</span>
              </span>
            </label>
          </div>

          {errors.consentHealthData && (
            <p id="consent-error" role="alert" className="text-base font-bold text-red-800">
              {errors.consentHealthData}
            </p>
          )}
        </fieldset>
      );
  }
}

interface YesNoStepParams {
  headingRef: React.RefObject<HTMLHeadingElement | null>;
  question: string;
  description: string;
  name: string;
  yesLabel: string;
  noLabel: string;
  value: boolean;
  onChange: (value: boolean) => void;
}

function renderYesNoStep({
  headingRef,
  question,
  description,
  name,
  yesLabel,
  noLabel,
  value,
  onChange,
}: YesNoStepParams) {
  return (
    <fieldset className="m-0 flex flex-col gap-4 border-0 p-0">
      <legend className="mb-1 w-full">
        <h2
          ref={headingRef}
          tabIndex={-1}
          className="text-2xl font-bold leading-snug text-foreground outline-none"
        >
          {question}
        </h2>
      </legend>
      <p className="text-base text-muted-foreground">{description}</p>
      <div className="grid gap-3 sm:grid-cols-2">
        {[
          { optionValue: false, id: `${name}-no`, label: noLabel },
          { optionValue: true, id: `${name}-yes`, label: yesLabel },
        ].map((item) => {
          const checked = value === item.optionValue;
          return (
            <div key={item.id} className="relative">
              <input
                id={item.id}
                type="radio"
                name={name}
                value={String(item.optionValue)}
                checked={checked}
                onChange={() => onChange(item.optionValue)}
                className="peer sr-only"
              />
              <label
                htmlFor={item.id}
                className={`flex min-h-16 cursor-pointer items-center justify-between gap-3 rounded-xl border-2 px-4 py-4 text-lg transition-colors peer-focus-visible:outline-3 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-brand motion-reduce:transition-none ${
                  checked
                    ? "border-brand bg-accent font-bold text-foreground"
                    : "border-input bg-card text-foreground hover:bg-muted/60"
                }`}
              >
                <span>{item.label}</span>
                <span
                  aria-hidden="true"
                  className={`flex size-6 shrink-0 items-center justify-center rounded-full border-2 ${
                    checked ? "border-brand bg-brand text-white" : "border-input bg-white"
                  }`}
                >
                  {checked && <Check className="size-4" />}
                </span>
              </label>
            </div>
          );
        })}
      </div>
    </fieldset>
  );
}

function renderSummaryValue(stepId: StepId, draft: FamilyFormDraft): string {
  switch (stepId) {
    case "relationship":
      return labelForRelationship(draft.relationship);
    case "recipient_identity":
      return `${draft.recipientFirstName.trim() || "—"}, nato/a nel ${draft.recipientBirthYear || "—"}`;
    case "municipality":
      return draft.municipality
        ? formatPlace({ municipality: draft.municipality, address: draft.address })
        : "Non selezionato";
    case "needs":
      return draft.functionalNeeds.length > 0
        ? draft.functionalNeeds.map(labelForNeed).join(", ")
        : "Nessun bisogno selezionato";
    case "care_type":
      return labelForCareType(draft.careType);
    case "schedule": {
      const days =
        draft.weekdays.length > 0
          ? draft.weekdays.map(labelForWeekday).join(", ")
          : "Nessun giorno";
      if (draft.careType === "live_in") {
        return `${days} (convivenza)`;
      }
      return `${days}, dalle ${draft.startTime || "—"} alle ${draft.endTime || "—"}`;
    }
    case "period":
      return draft.periodEnd
        ? `Dal ${formatIsoDateItalian(draft.periodStart)} al ${formatIsoDateItalian(draft.periodEnd)}`
        : `Dal ${formatIsoDateItalian(draft.periodStart)} (senza data di fine)`;
    case "private_room":
      return draft.privateRoomAvailable === true
        ? "Sì, disponibile"
        : draft.privateRoomAvailable === false
          ? "No"
          : "Non indicato";
    case "languages":
      return draft.languages.map(labelForLanguage).join(", ");
    case "diet_cooking": {
      const parts: string[] = [];
      if (draft.diet.length > 0) {
        parts.push(draft.diet.map(labelForDiet).join(", "));
      }
      if (draft.cookingHabits.trim()) {
        parts.push(draft.cookingHabits.trim());
      }
      return parts.length > 0 ? parts.join(" — ") : "Nessuna esigenza particolare";
    }
    case "religious_practices":
      return draft.religiousPracticesToRespect.trim() || "Nessuna indicazione";
    case "pets":
      return draft.petsAtHome ? "Sì, ci sono animali" : "No";
    case "smoking":
      return draft.smokingOk ? "Sì, consentito" : "No";
    case "driver":
      return draft.needsDriver ? "Sì, serve la patente" : "No";
    case "intimate_care":
      return labelForIntimateCare(draft.intimateCareGenderPreference);
    case "free_text":
      return draft.freeText.trim() || "Nessuna nota aggiuntiva";
    case "contact": {
      const fullName =
        `${draft.requesterFirstName.trim()} ${draft.requesterLastName.trim()}`.trim();
      const phonePart = draft.requesterPhone.trim() ? ` · Tel: ${draft.requesterPhone.trim()}` : "";
      const callPart = draft.prefersPhoneCall ? " (preferisce telefonata)" : "";
      return `${fullName || "—"} · ${draft.requesterEmail.trim() || "—"}${phonePart}${callPart}`;
    }
    case "consent":
      return draft.consentHealthData ? "Consenso prestato" : "Non prestato";
    case "summary":
      return "";
  }
}

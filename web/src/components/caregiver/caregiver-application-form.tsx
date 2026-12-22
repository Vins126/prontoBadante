"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState, useSyncExternalStore, type FormEvent } from "react";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Check,
  Eye,
  EyeOff,
  Loader2,
  Plus,
  Send,
  Trash2,
  X,
} from "lucide-react";

import { AddressPicker } from "@/components/address/address-picker";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  api,
  extractFieldErrors,
  extractProblemMessage,
  toApiError,
  unwrap,
  useApi,
} from "@/lib/api/client";

import {
  MAX_BIO_LENGTH,
  MAX_COOKING_STYLE_LENGTH,
  MAX_DISTANCE_KM,
  MAX_NAME_LENGTH,
  MAX_PASSWORD_LENGTH,
  MAX_QUALIFICATION_TEXT_LENGTH,
  MAX_WEEKS,
  MAX_YEARS_EXPERIENCE,
  MIN_PASSWORD_LENGTH,
  buildCaregiverApplicationPayload,
  createEmptyAvailability,
  createEmptyLanguage,
  createEmptyQualification,
  createInitialFormState,
  errorLabelForKey,
  fieldIdForErrorKey,
  hasNul,
  normalizeServerFieldErrors,
  stepForErrorKey,
  validateAllSteps,
  validateStep,
  type AvailabilityDraft,
  type CaregiverFormState,
  type LanguageDraft,
  type QualificationDraft,
  type ValidationErrors,
} from "./form-state";
import {
  APPLICATION_STEPS,
  AVAILABILITY_TYPE_OPTIONS,
  DIET_OPTIONS,
  GENDER_OPTIONS,
  LANGUAGE_LEVEL_OPTIONS,
  LANGUAGE_OPTIONS,
  QUALIFICATION_TYPE_OPTIONS,
  SUGGESTED_COOKING_STYLES,
  WEEKDAY_OPTIONS,
  type AvailabilityType,
  type CaregiverSummary,
  type Diet,
  type Gender,
  type LanguageLevel,
  type QualificationType,
  type Skill,
  type SkillOut,
  type StepNumber,
} from "./labels";
import { MunicipalityCombobox } from "./municipality-combobox";
import { ConfirmationView, SummaryStep } from "./step-summary";
import { clearCaregiverDraft, loadCaregiverDraft, saveCaregiverDraft } from "./storage";

const SELECT_CLASSES =
  "h-12 w-full rounded-lg border border-input bg-background px-3 py-2 text-base text-foreground transition-colors outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 aria-invalid:border-destructive aria-invalid:ring-3 aria-invalid:ring-destructive/20";

const subscribeToNothing = () => () => {};

/** The saved answers live in sessionStorage, so the form renders only in the browser. */
export function CaregiverApplicationForm() {
  const isBrowser = useSyncExternalStore(
    subscribeToNothing,
    () => true,
    () => false,
  );
  if (!isBrowser) return <p role="status">Prepariamo il modulo...</p>;
  return <ApplicationForm />;
}

function ApplicationForm() {
  const [saved, setSaved] = useState(loadCaregiverDraft);
  const [step, setStep] = useState<StepNumber>(saved?.step ?? 1);
  const [highestStepVisited, setHighestStepVisited] = useState<StepNumber>(
    saved?.highestStepVisited ?? 1,
  );
  const [state, setState] = useState<CaregiverFormState>(
    () => saved?.state ?? createInitialFormState(),
  );
  const [errors, setErrors] = useState<ValidationErrors>({});
  const [formBannerError, setFormBannerError] = useState<string | null>(null);
  const [showPassword, setShowPassword] = useState(false);
  const [cookingInput, setCookingInput] = useState("");
  const [cookingInputError, setCookingInputError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submittedSummary, setSubmittedSummary] = useState<CaregiverSummary | null>(null);
  const [errorFocusTick, setErrorFocusTick] = useState(0);

  const submittingRef = useRef(false);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const errorSummaryRef = useRef<HTMLDivElement>(null);
  const pendingFocusIdRef = useRef<string | null>(null);
  const hasMountedRef = useRef(false);

  const {
    data: skillsList,
    error: skillsError,
    isLoading: skillsLoading,
    refetch: refetchSkills,
  } = useApi<SkillOut[]>(
    async (signal) => unwrap(await api.GET("/reference/skills", { signal })),
    [],
  );

  const skillMap = useMemo(() => {
    const map = new Map<Skill, SkillOut>();
    if (skillsList) {
      for (const item of skillsList) {
        map.set(item.code, item);
      }
    }
    return map;
  }, [skillsList]);

  const activitySkills = useMemo(
    () => (skillsList ?? []).filter((item) => item.kind === "activity"),
    [skillsList],
  );
  const conditionSkills = useMemo(
    () => (skillsList ?? []).filter((item) => item.kind === "condition"),
    [skillsList],
  );

  // Keep the answers across reloads. An untouched form leaves nothing behind.
  const touchedRef = useRef(saved !== null);
  const firstStateRef = useRef(state);
  useEffect(() => {
    if (submittedSummary) return;
    if (state !== firstStateRef.current || step !== 1) touchedRef.current = true;
    if (touchedRef.current) saveCaregiverDraft({ step, highestStepVisited, state });
  }, [step, highestStepVisited, state, submittedSummary]);

  function handleStartOver() {
    const empty = createInitialFormState();
    clearCaregiverDraft();
    touchedRef.current = false;
    firstStateRef.current = empty;
    setSaved(null);
    setState(empty);
    setErrors({});
    setFormBannerError(null);
    setHighestStepVisited(1);
    setStep(1);
  }

  useEffect(() => {
    if (!hasMountedRef.current) {
      hasMountedRef.current = true;
      return;
    }
    if (pendingFocusIdRef.current) {
      const targetId = pendingFocusIdRef.current;
      pendingFocusIdRef.current = null;
      if (targetId === "__error_summary__") {
        errorSummaryRef.current?.focus();
      } else {
        document.getElementById(targetId)?.focus();
      }
      return;
    }
    headingRef.current?.focus();
  }, [step, submittedSummary]);

  useEffect(() => {
    if (errorFocusTick > 0) {
      errorSummaryRef.current?.focus();
    }
  }, [errorFocusTick]);

  function clearFieldError(key: string) {
    setErrors((prev) => {
      if (!Object.hasOwn(prev, key)) return prev;
      const next = { ...prev };
      delete next[key];
      return next;
    });
  }

  function clearErrorsWithPrefix(prefix: string) {
    setErrors((prev) => {
      let changed = false;
      const next: ValidationErrors = {};
      for (const [k, v] of Object.entries(prev)) {
        if (k === prefix || k.startsWith(`${prefix}.`)) {
          changed = true;
        } else {
          next[k] = v;
        }
      }
      return changed ? next : prev;
    });
  }

  function focusErrorSummary() {
    setErrorFocusTick((n) => n + 1);
  }

  function navigateToErrorField(key: string) {
    const targetStep = stepForErrorKey(key);
    const targetId = fieldIdForErrorKey(key);
    if (targetStep !== step && targetStep < 8) {
      pendingFocusIdRef.current = targetId;
      setStep(targetStep);
    } else {
      document.getElementById(targetId)?.focus();
    }
  }

  function goToStep(target: StepNumber) {
    setFormBannerError(null);
    setStep(target);
  }

  function handleBack() {
    if (step > 1) {
      setFormBannerError(null);
      setStep((step - 1) as StepNumber);
    }
  }

  function handleNext() {
    // A cooking style typed but not added yet would be lost silently: add it first.
    if (step === 7 && !handleAddCookingStyle()) {
      document.getElementById("cooking-style-input")?.focus();
      return;
    }
    const stepErrors = validateStep(step, state);
    // Keep server/other-step errors only for steps other than the current step.
    const merged: ValidationErrors = {};
    for (const [key, value] of Object.entries(errors)) {
      if (stepForErrorKey(key) !== step) {
        merged[key] = value;
      }
    }
    Object.assign(merged, stepErrors);

    if (Object.keys(stepErrors).length > 0) {
      setErrors(merged);
      setFormBannerError(null);
      focusErrorSummary();
      return;
    }

    setErrors(merged);
    setFormBannerError(null);
    const nextStep = Math.min(8, step + 1) as StepNumber;
    setStep(nextStep);
    setHighestStepVisited((prev) => (nextStep > prev ? nextStep : prev));
  }

  async function handleSubmitApplication() {
    if (submittingRef.current) return;

    const allErrors = validateAllSteps(state);
    if (Object.keys(allErrors).length > 0) {
      setErrors(allErrors);
      setFormBannerError("Alcuni campi richiedono attenzione prima di inviare la candidatura.");
      const firstKey = Object.keys(allErrors)[0];
      const firstStep = stepForErrorKey(firstKey);
      if (firstStep !== step) {
        pendingFocusIdRef.current = "__error_summary__";
        setStep(firstStep);
      } else {
        focusErrorSummary();
      }
      return;
    }

    submittingRef.current = true;
    setIsSubmitting(true);
    setFormBannerError(null);
    setErrors({});

    try {
      const payload = buildCaregiverApplicationPayload(state);
      const summary = unwrap(
        await api.POST("/caregivers/applications", {
          body: payload,
        }),
      );
      clearCaregiverDraft();
      setSubmittedSummary(summary);
    } catch (err: unknown) {
      const apiError = toApiError(err);
      const rawFieldErrors = extractFieldErrors(apiError, apiError.status);
      const mappedFieldErrors = normalizeServerFieldErrors(rawFieldErrors, state);
      const bannerMessage = extractProblemMessage(apiError, apiError.status);

      setErrors(mappedFieldErrors);
      setFormBannerError(bannerMessage);

      const errorKeys = Object.keys(mappedFieldErrors);
      if (errorKeys.length > 0) {
        const earliestStep = errorKeys.reduce<StepNumber>((minStep, key) => {
          const candidate = stepForErrorKey(key);
          return candidate < minStep ? candidate : minStep;
        }, 8);

        if (earliestStep < 8 && earliestStep !== step) {
          pendingFocusIdRef.current = "__error_summary__";
          setStep(earliestStep);
        } else {
          focusErrorSummary();
        }
      } else {
        focusErrorSummary();
      }
    } finally {
      submittingRef.current = false;
      setIsSubmitting(false);
    }
  }

  function handleFormSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (step < 8) {
      handleNext();
    } else {
      void handleSubmitApplication();
    }
  }

  // --- Step 3 helpers (Languages) ---
  function updateLanguage(index: number, patch: Partial<LanguageDraft>) {
    setState((prev) => ({
      ...prev,
      languages: prev.languages.map((item, idx) => (idx === index ? { ...item, ...patch } : item)),
    }));
    clearErrorsWithPrefix("languages");
  }

  function addLanguage() {
    setState((prev) => ({
      ...prev,
      languages: [...prev.languages, createEmptyLanguage()],
    }));
    clearFieldError("languages");
  }

  function removeLanguage(index: number) {
    setState((prev) => ({
      ...prev,
      languages: prev.languages.filter((_, idx) => idx !== index),
    }));
    clearErrorsWithPrefix("languages");
  }

  // --- Step 4 helpers (Skills) ---
  function toggleSkill(code: Skill, checked: boolean) {
    setState((prev) => {
      const existing = prev.skills[code];
      return {
        ...prev,
        skills: {
          ...prev.skills,
          [code]: {
            selected: checked,
            years_experience: existing?.years_experience ?? "1",
          },
        },
      };
    });
    clearFieldError(`skills.${code}.years_experience`);
    clearFieldError("skills");
  }

  function updateSkillYears(code: Skill, value: string) {
    setState((prev) => ({
      ...prev,
      skills: {
        ...prev.skills,
        [code]: {
          selected: true,
          years_experience: value,
        },
      },
    }));
    clearFieldError(`skills.${code}.years_experience`);
  }

  // --- Step 5 helpers (Qualifications) ---
  function addQualification() {
    setState((prev) => ({
      ...prev,
      qualifications: [...prev.qualifications, createEmptyQualification()],
    }));
  }

  function updateQualification(index: number, patch: Partial<QualificationDraft>) {
    setState((prev) => ({
      ...prev,
      qualifications: prev.qualifications.map((item, idx) =>
        idx === index ? { ...item, ...patch } : item,
      ),
    }));
    clearErrorsWithPrefix(`qualifications.${index}`);
    clearFieldError("qualifications");
  }

  function removeQualification(index: number) {
    setState((prev) => ({
      ...prev,
      qualifications: prev.qualifications.filter((_, idx) => idx !== index),
    }));
    clearErrorsWithPrefix("qualifications");
  }

  // --- Step 6 helpers (Availabilities) ---
  function addAvailability() {
    setState((prev) => ({
      ...prev,
      availabilities: [...prev.availabilities, createEmptyAvailability()],
    }));
    clearFieldError("availabilities");
  }

  function updateAvailability(index: number, patch: Partial<AvailabilityDraft>) {
    setState((prev) => ({
      ...prev,
      availabilities: prev.availabilities.map((item, idx) => {
        if (idx !== index) return item;
        const next = { ...item, ...patch };
        if (patch.type === "live_in") {
          next.start_time = "";
          next.end_time = "";
        }
        return next;
      }),
    }));
    clearErrorsWithPrefix(`availabilities.${index}`);
    clearFieldError("availabilities");
  }

  function toggleAvailabilityWeekday(index: number, day: number) {
    setState((prev) => ({
      ...prev,
      availabilities: prev.availabilities.map((item, idx) => {
        if (idx !== index) return item;
        const exists = item.weekdays.includes(day);
        const weekdays = exists
          ? item.weekdays.filter((d) => d !== day)
          : [...item.weekdays, day].sort((a, b) => a - b);
        return { ...item, weekdays };
      }),
    }));
    clearFieldError(`availabilities.${index}.schedule.weekdays`);
  }

  function removeAvailability(index: number) {
    setState((prev) => ({
      ...prev,
      availabilities: prev.availabilities.filter((_, idx) => idx !== index),
    }));
    clearErrorsWithPrefix("availabilities");
  }

  // --- Step 7 helpers (Cooking styles & Diets) ---
  function toggleSuggestedCookingStyle(style: string) {
    setState((prev) => {
      const normalized = style.toLowerCase();
      const exists = prev.cooking_styles.some((s) => s.toLowerCase() === normalized);
      return {
        ...prev,
        cooking_styles: exists
          ? prev.cooking_styles.filter((s) => s.toLowerCase() !== normalized)
          : [...prev.cooking_styles, style],
      };
    });
    clearFieldError("cooking_styles");
  }

  /** Adds the typed style. Returns false when it is not valid. */
  function handleAddCookingStyle(): boolean {
    const trimmed = cookingInput.trim();
    if (!trimmed) return true;
    if (hasNul(cookingInput)) {
      setCookingInputError("Contiene caratteri non validi.");
      return false;
    }
    if (trimmed.length > MAX_COOKING_STYLE_LENGTH) {
      setCookingInputError(
        `Ogni stile di cucina può contenere al massimo ${MAX_COOKING_STYLE_LENGTH} caratteri.`,
      );
      return false;
    }
    const alreadyPresent = state.cooking_styles.some(
      (item) => item.toLowerCase() === trimmed.toLowerCase(),
    );
    if (!alreadyPresent) {
      setState((prev) => ({
        ...prev,
        cooking_styles: [...prev.cooking_styles, trimmed],
      }));
    }
    setCookingInput("");
    setCookingInputError(null);
    clearFieldError("cooking_styles");
    return true;
  }

  function removeCookingStyle(styleToRemove: string) {
    setState((prev) => ({
      ...prev,
      cooking_styles: prev.cooking_styles.filter((item) => item !== styleToRemove),
    }));
    clearFieldError("cooking_styles");
  }

  function toggleDiet(diet: Diet) {
    setState((prev) => ({
      ...prev,
      diets_handled: prev.diets_handled.includes(diet)
        ? prev.diets_handled.filter((d) => d !== diet)
        : [...prev.diets_handled, diet],
    }));
    clearFieldError("diets_handled");
  }

  const currentStepDef = APPLICATION_STEPS[step - 1];
  const errorEntries = Object.entries(errors);
  const showErrorSummary = Boolean(formBannerError) || errorEntries.length > 0;

  if (submittedSummary) {
    return (
      <div className="flex flex-col gap-6">
        <header className="flex flex-col gap-2">
          <h1 ref={headingRef} tabIndex={-1} className="text-3xl font-bold text-brand outline-none">
            Candidatura badante
          </h1>
        </header>
        <ConfirmationView summary={submittedSummary} />
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-col gap-3">
        <Link
          href="/"
          className="inline-flex w-fit items-center gap-1.5 text-sm font-medium text-brand underline underline-offset-4 hover:text-brand/80"
        >
          <ArrowLeft className="size-4" aria-hidden="true" />
          Torna alla home
        </Link>
        <h1 className="text-3xl font-bold tracking-tight text-brand">Candidatura badante</h1>
        <p className="text-base text-muted-foreground">
          Compila i passaggi qui sotto per iscriverti. Un nostro operatore verificherà il tuo
          profilo e ti contatterà per un colloquio.
        </p>
      </header>

      {saved && (
        <div
          role="status"
          className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-brand/40 bg-brand/5 px-4 py-3"
        >
          <p className="text-base">
            Abbiamo conservato le tue risposte. Per sicurezza la password va scritta di nuovo.
          </p>
          <Button type="button" variant="outline" size="lg" onClick={handleStartOver}>
            Cancella tutto e ricomincia
          </Button>
        </div>
      )}

      <nav aria-label="Avanzamento candidatura" className="flex flex-col gap-3">
        <div className="flex items-center justify-between gap-2 text-sm font-medium text-muted-foreground">
          <span>
            Passo <strong className="text-foreground">{step}</strong> di {APPLICATION_STEPS.length}:{" "}
            <span className="text-foreground">{currentStepDef.shortTitle}</span>
          </span>
          <span>{Math.round((step / APPLICATION_STEPS.length) * 100)}%</span>
        </div>
        <progress
          value={step}
          max={APPLICATION_STEPS.length}
          aria-label={`Avanzamento: passo ${step} di ${APPLICATION_STEPS.length}`}
          className="h-2.5 w-full overflow-hidden rounded-full accent-brand [&::-moz-progress-bar]:bg-brand [&::-webkit-progress-bar]:bg-muted [&::-webkit-progress-value]:bg-brand"
        />
        <ol className="grid grid-cols-2 gap-1.5 sm:grid-cols-4">
          {APPLICATION_STEPS.map((item) => {
            const isCurrent = item.number === step;
            const isCompleted = item.number < step;
            const isClickable = item.number <= highestStepVisited && item.number < step;
            return (
              <li
                key={item.number}
                aria-current={isCurrent ? "step" : undefined}
                className={`rounded-lg border px-2.5 py-2 text-xs font-medium ${
                  isCurrent
                    ? "border-brand bg-brand/10 text-foreground"
                    : isCompleted
                      ? "border-brand/40 bg-background text-foreground"
                      : "border-border bg-muted/40 text-muted-foreground"
                }`}
              >
                {isClickable ? (
                  <button
                    type="button"
                    onClick={() => goToStep(item.number)}
                    className="flex w-full items-center gap-1.5 text-left underline-offset-2 hover:underline"
                  >
                    <Check className="size-3.5 shrink-0 text-brand" aria-hidden="true" />
                    <span className="truncate">
                      {item.number}. {item.shortTitle}
                    </span>
                  </button>
                ) : (
                  <span className="flex items-center gap-1.5">
                    <span
                      className={`inline-flex size-4 shrink-0 items-center justify-center rounded-full text-[11px] font-bold ${
                        isCurrent
                          ? "bg-brand text-primary-foreground"
                          : "bg-muted text-muted-foreground"
                      }`}
                    >
                      {item.number}
                    </span>
                    <span className="truncate">{item.shortTitle}</span>
                  </span>
                )}
              </li>
            );
          })}
        </ol>
      </nav>

      <Card className="border-border shadow-sm">
        <CardHeader className="gap-1.5 border-b border-border pb-4">
          <CardTitle>
            <h2
              ref={headingRef}
              tabIndex={-1}
              className="text-2xl font-bold tracking-tight text-foreground outline-none"
            >
              {step}. {currentStepDef.title}
            </h2>
          </CardTitle>
          <CardDescription className="text-base text-muted-foreground">
            {currentStepDef.description}
          </CardDescription>
        </CardHeader>

        <CardContent className="pt-2">
          {showErrorSummary && (
            <div
              ref={errorSummaryRef}
              tabIndex={-1}
              role="alert"
              className="mb-6 rounded-xl border-2 border-destructive/50 bg-destructive/10 p-4 text-destructive outline-none"
            >
              <div className="flex items-start gap-2.5">
                <AlertCircle className="mt-0.5 size-5 shrink-0" aria-hidden="true" />
                <div className="flex flex-col gap-2">
                  <p className="text-base font-bold">
                    {formBannerError ?? "Controlla i campi evidenziati per continuare."}
                  </p>
                  {errorEntries.length > 0 && (
                    <ul className="list-disc space-y-1 pl-5 text-sm">
                      {errorEntries.map(([key, message]) => {
                        const targetStep = stepForErrorKey(key);
                        const stepSuffix =
                          targetStep !== step && targetStep < 8 ? ` (Passo ${targetStep})` : "";
                        return (
                          <li key={key}>
                            <button
                              type="button"
                              onClick={() => navigateToErrorField(key)}
                              className="text-left underline underline-offset-2 hover:text-destructive/80"
                            >
                              <strong>
                                {errorLabelForKey(key)}
                                {stepSuffix}:
                              </strong>{" "}
                              {message}
                            </button>
                          </li>
                        );
                      })}
                    </ul>
                  )}
                </div>
              </div>
            </div>
          )}

          <form onSubmit={handleFormSubmit} noValidate className="flex flex-col gap-6">
            {/* STEP 1: Dati personali */}
            {step === 1 && (
              <div className="flex flex-col gap-5">
                <div className="grid gap-5 sm:grid-cols-2">
                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor="first_name" className="text-base font-medium">
                      Nome <span aria-hidden="true">*</span>
                    </Label>
                    <Input
                      id="first_name"
                      name="first_name"
                      type="text"
                      autoComplete="given-name"
                      enterKeyHint="next"
                      maxLength={MAX_NAME_LENGTH}
                      required
                      value={state.first_name}
                      onChange={(e) => {
                        setState((prev) => ({ ...prev, first_name: e.target.value }));
                        clearFieldError("first_name");
                      }}
                      aria-invalid={errors.first_name ? "true" : "false"}
                      aria-describedby={errors.first_name ? "first_name-error" : undefined}
                      className="h-12 text-base"
                    />
                    {errors.first_name && (
                      <p id="first_name-error" className="text-sm font-medium text-destructive">
                        {errors.first_name}
                      </p>
                    )}
                  </div>

                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor="last_name" className="text-base font-medium">
                      Cognome <span aria-hidden="true">*</span>
                    </Label>
                    <Input
                      id="last_name"
                      name="last_name"
                      type="text"
                      autoComplete="family-name"
                      enterKeyHint="next"
                      maxLength={MAX_NAME_LENGTH}
                      required
                      value={state.last_name}
                      onChange={(e) => {
                        setState((prev) => ({ ...prev, last_name: e.target.value }));
                        clearFieldError("last_name");
                      }}
                      aria-invalid={errors.last_name ? "true" : "false"}
                      aria-describedby={errors.last_name ? "last_name-error" : undefined}
                      className="h-12 text-base"
                    />
                    {errors.last_name && (
                      <p id="last_name-error" className="text-sm font-medium text-destructive">
                        {errors.last_name}
                      </p>
                    )}
                  </div>
                </div>

                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="birth_date" className="text-base font-medium">
                    Data di nascita <span aria-hidden="true">*</span>
                  </Label>
                  <p id="birth_date-hint" className="text-sm text-muted-foreground">
                    Per candidarti devi avere almeno 18 anni.
                  </p>
                  <Input
                    id="birth_date"
                    name="birth_date"
                    type="date"
                    autoComplete="bday"
                    enterKeyHint="next"
                    required
                    value={state.birth_date}
                    onChange={(e) => {
                      setState((prev) => ({ ...prev, birth_date: e.target.value }));
                      clearFieldError("birth_date");
                    }}
                    aria-invalid={errors.birth_date ? "true" : "false"}
                    aria-describedby={
                      errors.birth_date ? "birth_date-hint birth_date-error" : "birth_date-hint"
                    }
                    className="h-12 max-w-xs text-base"
                  />
                  {errors.birth_date && (
                    <p id="birth_date-error" className="text-sm font-medium text-destructive">
                      {errors.birth_date}
                    </p>
                  )}
                </div>

                <fieldset
                  aria-describedby={errors.gender ? "gender-hint gender-error" : "gender-hint"}
                  className="flex flex-col gap-2"
                >
                  <legend className="text-base font-medium">
                    Genere <span aria-hidden="true">*</span>
                  </legend>
                  <p id="gender-hint" className="text-sm text-muted-foreground">
                    Usato solo quando una famiglia esprime una preferenza per la cura intima.
                  </p>
                  <div className="flex flex-wrap gap-3 pt-1">
                    {GENDER_OPTIONS.map((option) => (
                      <label
                        key={option.value}
                        htmlFor={`gender-${option.value}`}
                        className="flex min-h-12 cursor-pointer items-center gap-2.5 rounded-lg border border-input px-4 py-2 text-base has-[:checked]:border-brand has-[:checked]:bg-brand/10"
                      >
                        <input
                          id={`gender-${option.value}`}
                          name="gender"
                          type="radio"
                          value={option.value}
                          checked={state.gender === option.value}
                          onChange={() => {
                            setState((prev) => ({ ...prev, gender: option.value as Gender }));
                            clearFieldError("gender");
                          }}
                          className="size-5 accent-brand"
                        />
                        <span>{option.label}</span>
                      </label>
                    ))}
                  </div>
                  {errors.gender && (
                    <p id="gender-error" className="text-sm font-medium text-destructive">
                      {errors.gender}
                    </p>
                  )}
                </fieldset>

                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="email" className="text-base font-medium">
                    Email <span aria-hidden="true">*</span>
                  </Label>
                  <Input
                    id="email"
                    name="email"
                    type="email"
                    autoComplete="username"
                    spellCheck={false}
                    autoCapitalize="none"
                    enterKeyHint="next"
                    required
                    value={state.email}
                    onChange={(e) => {
                      setState((prev) => ({ ...prev, email: e.target.value }));
                      clearFieldError("email");
                    }}
                    aria-invalid={errors.email ? "true" : "false"}
                    aria-describedby={errors.email ? "email-error" : undefined}
                    placeholder="nome.cognome@example.org"
                    className="h-12 text-base"
                  />
                  {errors.email && (
                    <p id="email-error" className="text-sm font-medium text-destructive">
                      {errors.email}
                    </p>
                  )}
                </div>

                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="phone" className="text-base font-medium">
                    Telefono <span aria-hidden="true">*</span>
                  </Label>
                  <p id="phone-hint" className="text-sm text-muted-foreground">
                    Inserisci un numero valido (da 6 a 20 cifre o spazi, es. +39 333 1234567).
                  </p>
                  <Input
                    id="phone"
                    name="phone"
                    type="tel"
                    autoComplete="tel"
                    enterKeyHint="next"
                    required
                    value={state.phone}
                    onChange={(e) => {
                      setState((prev) => ({ ...prev, phone: e.target.value }));
                      clearFieldError("phone");
                    }}
                    aria-invalid={errors.phone ? "true" : "false"}
                    aria-describedby={errors.phone ? "phone-hint phone-error" : "phone-hint"}
                    placeholder="+39 333 1234567"
                    className="h-12 text-base"
                  />
                  {errors.phone && (
                    <p id="phone-error" className="text-sm font-medium text-destructive">
                      {errors.phone}
                    </p>
                  )}
                </div>

                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="password" className="text-base font-medium">
                    Password <span aria-hidden="true">*</span>
                  </Label>
                  <p id="password-hint" className="text-sm text-muted-foreground">
                    Almeno {MIN_PASSWORD_LENGTH} caratteri (massimo {MAX_PASSWORD_LENGTH}). Ti
                    servirà per accedere al tuo profilo.
                  </p>
                  <div className="relative flex items-center">
                    <Input
                      id="password"
                      name="password"
                      type={showPassword ? "text" : "password"}
                      autoComplete="new-password"
                      enterKeyHint="next"
                      minLength={MIN_PASSWORD_LENGTH}
                      maxLength={MAX_PASSWORD_LENGTH}
                      required
                      value={state.password}
                      onChange={(e) => {
                        setState((prev) => ({ ...prev, password: e.target.value }));
                        clearFieldError("password");
                      }}
                      aria-invalid={errors.password ? "true" : "false"}
                      aria-describedby={
                        errors.password ? "password-hint password-error" : "password-hint"
                      }
                      className="h-12 pr-12 text-base"
                    />
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      onClick={() => setShowPassword((prev) => !prev)}
                      aria-pressed={showPassword}
                      aria-label={showPassword ? "Nascondi password" : "Mostra password"}
                      className="absolute right-1.5 size-10 text-muted-foreground hover:text-foreground"
                    >
                      {showPassword ? (
                        <EyeOff className="size-4" aria-hidden="true" />
                      ) : (
                        <Eye className="size-4" aria-hidden="true" />
                      )}
                    </Button>
                  </div>
                  {errors.password && (
                    <p id="password-error" className="text-sm font-medium text-destructive">
                      {errors.password}
                    </p>
                  )}
                </div>
              </div>
            )}

            {/* STEP 2: Zona e spostamenti */}
            {step === 2 && (
              <div className="flex flex-col gap-6">
                <div className="flex flex-col gap-2">
                  <AddressPicker
                    inputId="municipality-input"
                    hintId="address-hint"
                    heading={
                      <div className="flex flex-col gap-1.5">
                        <Label htmlFor="municipality-input" className="text-base font-medium">
                          Indirizzo di casa <span aria-hidden="true">*</span>
                        </Label>
                        <p id="address-hint" className="text-sm text-muted-foreground">
                          Scrivi la via e il comune, poi scegli l&apos;indirizzo dall&apos;elenco.
                          Serve a proporti famiglie vicine: lo vedono solo i nostri operatori.
                        </p>
                        {errors.municipality_code && (
                          <p id="address-error" className="text-sm font-medium text-destructive">
                            {errors.municipality_code}
                          </p>
                        )}
                      </div>
                    }
                    value={{ municipality: state.municipality, address: state.address }}
                    onChange={({ municipality, address }) => {
                      setState((prev) => ({
                        ...prev,
                        municipality,
                        municipality_code: municipality ? municipality.istat_code : "",
                        address,
                      }));
                      clearFieldError("municipality_code");
                    }}
                    invalid={Boolean(errors.municipality_code)}
                    errorId="address-error"
                    positionHint="Solo se adesso sei a casa tua."
                    municipalityField={
                      <MunicipalityCombobox
                        id="municipality-input"
                        selected={state.municipality}
                        onSelect={(municipality) =>
                          setState((prev) => ({
                            ...prev,
                            municipality,
                            address: null,
                            municipality_code: municipality ? municipality.istat_code : "",
                          }))
                        }
                        error={errors.municipality_code}
                        onClearError={() => clearFieldError("municipality_code")}
                      />
                    }
                  />
                </div>

                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="max_distance_km" className="text-base font-medium">
                    Raggio massimo di spostamento (km) <span aria-hidden="true">*</span>
                  </Label>
                  <p id="max_distance_km-hint" className="text-sm text-muted-foreground">
                    Indica fino a quanti chilometri da casa puoi spostarti (da 0 a {MAX_DISTANCE_KM}{" "}
                    km).
                  </p>
                  <Input
                    id="max_distance_km"
                    name="max_distance_km"
                    type="text"
                    inputMode="numeric"
                    enterKeyHint="next"
                    required
                    value={state.max_distance_km}
                    onChange={(e) => {
                      setState((prev) => ({ ...prev, max_distance_km: e.target.value }));
                      clearFieldError("max_distance_km");
                    }}
                    aria-invalid={errors.max_distance_km ? "true" : "false"}
                    aria-describedby={
                      errors.max_distance_km
                        ? "max_distance_km-hint max_distance_km-error"
                        : "max_distance_km-hint"
                    }
                    className="h-12 max-w-[10rem] text-base"
                  />
                  {errors.max_distance_km && (
                    <p id="max_distance_km-error" className="text-sm font-medium text-destructive">
                      {errors.max_distance_km}
                    </p>
                  )}
                </div>

                <fieldset className="flex flex-col gap-3">
                  <legend className="text-base font-medium">Patente e auto</legend>
                  <label
                    htmlFor="has_driving_license"
                    className="flex min-h-12 cursor-pointer items-center gap-3 rounded-lg border border-input px-4 py-2.5 text-base has-[:checked]:border-brand has-[:checked]:bg-brand/10"
                  >
                    <input
                      id="has_driving_license"
                      name="has_driving_license"
                      type="checkbox"
                      checked={state.has_driving_license}
                      onChange={(e) =>
                        setState((prev) => ({ ...prev, has_driving_license: e.target.checked }))
                      }
                      className="size-5 accent-brand"
                    />
                    <span>Ho la patente di guida</span>
                  </label>
                  <label
                    htmlFor="has_car"
                    className="flex min-h-12 cursor-pointer items-center gap-3 rounded-lg border border-input px-4 py-2.5 text-base has-[:checked]:border-brand has-[:checked]:bg-brand/10"
                  >
                    <input
                      id="has_car"
                      name="has_car"
                      type="checkbox"
                      checked={state.has_car}
                      onChange={(e) => setState((prev) => ({ ...prev, has_car: e.target.checked }))}
                      className="size-5 accent-brand"
                    />
                    <span>Ho un&apos;auto propria</span>
                  </label>
                </fieldset>
              </div>
            )}

            {/* STEP 3: Lingue */}
            {step === 3 && (
              <div className="flex flex-col gap-5">
                {errors.languages && (
                  <p className="text-sm font-medium text-destructive">{errors.languages}</p>
                )}

                {state.languages.map((item, idx) => {
                  const langErr = errors[`languages.${idx}.language`];
                  const levelErr = errors[`languages.${idx}.level`];
                  return (
                    <fieldset
                      key={item.id}
                      className="flex flex-col gap-4 rounded-xl border border-border p-4"
                    >
                      <legend className="px-1 text-base font-bold">Lingua {idx + 1}</legend>
                      {state.languages.length > 1 && (
                        <div className="flex justify-end">
                          <Button
                            type="button"
                            variant="destructive"
                            size="sm"
                            onClick={() => removeLanguage(idx)}
                            aria-label={`Rimuovi lingua ${idx + 1}`}
                            className="min-h-10 gap-1.5"
                          >
                            <Trash2 className="size-4" aria-hidden="true" />
                            Rimuovi
                          </Button>
                        </div>
                      )}

                      <div className="grid gap-4 sm:grid-cols-2">
                        <div className="flex flex-col gap-1.5">
                          <Label htmlFor={`lang-${idx}-language`} className="text-base font-medium">
                            Lingua <span aria-hidden="true">*</span>
                          </Label>
                          <select
                            id={`lang-${idx}-language`}
                            name={`languages.${idx}.language`}
                            required
                            value={item.language}
                            onChange={(e) => updateLanguage(idx, { language: e.target.value })}
                            aria-invalid={langErr ? "true" : "false"}
                            aria-describedby={langErr ? `lang-${idx}-language-error` : undefined}
                            className={SELECT_CLASSES}
                          >
                            <option value="">Seleziona una lingua...</option>
                            {LANGUAGE_OPTIONS.map((opt) => (
                              <option key={opt.code} value={opt.code}>
                                {opt.label}
                              </option>
                            ))}
                          </select>
                          {langErr && (
                            <p
                              id={`lang-${idx}-language-error`}
                              className="text-sm font-medium text-destructive"
                            >
                              {langErr}
                            </p>
                          )}
                        </div>

                        <div className="flex flex-col gap-1.5">
                          <Label htmlFor={`lang-${idx}-level`} className="text-base font-medium">
                            Livello <span aria-hidden="true">*</span>
                          </Label>
                          <select
                            id={`lang-${idx}-level`}
                            name={`languages.${idx}.level`}
                            required
                            value={item.level}
                            onChange={(e) =>
                              updateLanguage(idx, { level: e.target.value as LanguageLevel | "" })
                            }
                            aria-invalid={levelErr ? "true" : "false"}
                            aria-describedby={levelErr ? `lang-${idx}-level-error` : undefined}
                            className={SELECT_CLASSES}
                          >
                            <option value="">Seleziona il livello...</option>
                            {LANGUAGE_LEVEL_OPTIONS.map((opt) => (
                              <option key={opt.value} value={opt.value}>
                                {opt.label}
                              </option>
                            ))}
                          </select>
                          {levelErr && (
                            <p
                              id={`lang-${idx}-level-error`}
                              className="text-sm font-medium text-destructive"
                            >
                              {levelErr}
                            </p>
                          )}
                        </div>
                      </div>
                    </fieldset>
                  );
                })}

                <Button
                  type="button"
                  variant="outline"
                  size="lg"
                  onClick={addLanguage}
                  className="min-h-12 w-fit gap-2 text-base"
                >
                  <Plus className="size-4" aria-hidden="true" />
                  Aggiungi un&apos;altra lingua
                </Button>
              </div>
            )}

            {/* STEP 4: Competenze */}
            {step === 4 && (
              <div className="flex flex-col gap-6">
                {skillsLoading && (
                  <div className="flex items-center gap-2 text-base text-muted-foreground">
                    <Loader2 className="size-5 animate-spin" aria-hidden="true" />
                    <span>Caricamento elenco competenze...</span>
                  </div>
                )}

                {skillsError && (
                  <div
                    role="alert"
                    className="flex flex-col gap-3 rounded-lg border border-destructive/40 bg-destructive/10 p-4 text-sm text-destructive"
                  >
                    <p>{extractProblemMessage(skillsError, skillsError.status)}</p>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={refetchSkills}
                      className="min-h-10 w-fit"
                    >
                      Riprova a caricare le competenze
                    </Button>
                  </div>
                )}

                {!skillsLoading && !skillsError && (
                  <>
                    {[
                      {
                        legend: "Attività di assistenza",
                        items: activitySkills,
                      },
                      {
                        legend: "Condizioni ed esperienze specifiche",
                        items: conditionSkills,
                      },
                    ].map(
                      (group) =>
                        group.items.length > 0 && (
                          <fieldset key={group.legend} className="flex flex-col gap-3">
                            <legend className="text-lg font-bold">{group.legend}</legend>
                            <div className="flex flex-col gap-3">
                              {group.items.map((skill) => {
                                const draft = state.skills[skill.code];
                                const checked = Boolean(draft?.selected);
                                const yearsErr = errors[`skills.${skill.code}.years_experience`];
                                return (
                                  <div
                                    key={skill.code}
                                    className={`rounded-xl border p-3.5 ${
                                      checked
                                        ? "border-brand bg-brand/5"
                                        : "border-border bg-background"
                                    }`}
                                  >
                                    <label
                                      htmlFor={`skill-${skill.code}`}
                                      className="flex min-h-10 cursor-pointer items-center gap-3 text-base font-medium"
                                    >
                                      <input
                                        id={`skill-${skill.code}`}
                                        name={`skills.${skill.code}`}
                                        type="checkbox"
                                        checked={checked}
                                        onChange={(e) => toggleSkill(skill.code, e.target.checked)}
                                        className="size-5 shrink-0 accent-brand"
                                      />
                                      <span>{skill.label_it}</span>
                                    </label>
                                    {checked && (
                                      <div className="mt-3 flex flex-col gap-1.5 pl-8">
                                        <Label
                                          htmlFor={`skill-${skill.code}-years`}
                                          className="text-sm font-medium"
                                        >
                                          Anni di esperienza — {skill.label_it}{" "}
                                          <span aria-hidden="true">*</span>
                                        </Label>
                                        <Input
                                          id={`skill-${skill.code}-years`}
                                          name={`skills.${skill.code}.years_experience`}
                                          type="text"
                                          inputMode="numeric"
                                          required
                                          value={draft?.years_experience ?? "1"}
                                          onChange={(e) =>
                                            updateSkillYears(skill.code, e.target.value)
                                          }
                                          aria-invalid={yearsErr ? "true" : "false"}
                                          aria-describedby={
                                            yearsErr ? `skill-${skill.code}-years-error` : undefined
                                          }
                                          placeholder={`0–${MAX_YEARS_EXPERIENCE}`}
                                          className="h-11 max-w-[9rem] text-base"
                                        />
                                        {yearsErr && (
                                          <p
                                            id={`skill-${skill.code}-years-error`}
                                            className="text-sm font-medium text-destructive"
                                          >
                                            {yearsErr}
                                          </p>
                                        )}
                                      </div>
                                    )}
                                  </div>
                                );
                              })}
                            </div>
                          </fieldset>
                        ),
                    )}
                  </>
                )}
              </div>
            )}

            {/* STEP 5: Qualifiche */}
            {step === 5 && (
              <div className="flex flex-col gap-5">
                {errors.qualifications && (
                  <p className="text-sm font-medium text-destructive">{errors.qualifications}</p>
                )}

                {state.qualifications.length === 0 ? (
                  <p className="rounded-xl border border-dashed border-border bg-muted/30 p-4 text-base text-muted-foreground">
                    Questo passaggio è facoltativo, ma per essere proposta alle famiglie ti servirà
                    almeno un attestato regionale, una qualifica OSS o UNI 11766, che controlleremo
                    insieme. Se hai attestati regionali, qualifica OSS, corsi di primo soccorso o
                    iscrizioni a registri, aggiungili qui; altrimenti puoi proseguire cliccando su{" "}
                    <strong>Avanti</strong>.
                  </p>
                ) : (
                  state.qualifications.map((item, idx) => {
                    const typeErr = errors[`qualifications.${idx}.type`];
                    const titleErr = errors[`qualifications.${idx}.title`];
                    const issuerErr = errors[`qualifications.${idx}.issuer`];
                    const issuedErr = errors[`qualifications.${idx}.issued_on`];
                    const expiresErr = errors[`qualifications.${idx}.expires_on`];

                    return (
                      <fieldset
                        key={item.id}
                        className="flex flex-col gap-4 rounded-xl border border-border p-4"
                      >
                        <legend className="px-1 text-base font-bold">Qualifica {idx + 1}</legend>
                        <div className="flex justify-end">
                          <Button
                            type="button"
                            variant="destructive"
                            size="sm"
                            onClick={() => removeQualification(idx)}
                            aria-label={`Rimuovi qualifica ${idx + 1}`}
                            className="min-h-10 gap-1.5"
                          >
                            <Trash2 className="size-4" aria-hidden="true" />
                            Rimuovi
                          </Button>
                        </div>

                        <div className="flex flex-col gap-1.5">
                          <Label htmlFor={`qual-${idx}-type`} className="text-base font-medium">
                            Tipo di qualifica <span aria-hidden="true">*</span>
                          </Label>
                          <select
                            id={`qual-${idx}-type`}
                            name={`qualifications.${idx}.type`}
                            required
                            value={item.type}
                            onChange={(e) =>
                              updateQualification(idx, {
                                type: e.target.value as QualificationType | "",
                              })
                            }
                            aria-invalid={typeErr ? "true" : "false"}
                            aria-describedby={typeErr ? `qual-${idx}-type-error` : undefined}
                            className={SELECT_CLASSES}
                          >
                            <option value="">Seleziona il tipo...</option>
                            {QUALIFICATION_TYPE_OPTIONS.map((opt) => (
                              <option key={opt.value} value={opt.value}>
                                {opt.label}
                              </option>
                            ))}
                          </select>
                          {typeErr && (
                            <p
                              id={`qual-${idx}-type-error`}
                              className="text-sm font-medium text-destructive"
                            >
                              {typeErr}
                            </p>
                          )}
                        </div>

                        <div className="flex flex-col gap-1.5">
                          <Label htmlFor={`qual-${idx}-issuer`} className="text-base font-medium">
                            Ente di rilascio <span aria-hidden="true">*</span>
                          </Label>
                          <Input
                            id={`qual-${idx}-issuer`}
                            name={`qualifications.${idx}.issuer`}
                            type="text"
                            maxLength={MAX_QUALIFICATION_TEXT_LENGTH}
                            required
                            value={item.issuer}
                            onChange={(e) => updateQualification(idx, { issuer: e.target.value })}
                            aria-invalid={issuerErr ? "true" : "false"}
                            aria-describedby={issuerErr ? `qual-${idx}-issuer-error` : undefined}
                            placeholder="Es. Regione Emilia-Romagna, Croce Rossa..."
                            className="h-12 text-base"
                          />
                          {issuerErr && (
                            <p
                              id={`qual-${idx}-issuer-error`}
                              className="text-sm font-medium text-destructive"
                            >
                              {issuerErr}
                            </p>
                          )}
                        </div>

                        <div className="flex flex-col gap-1.5">
                          <Label htmlFor={`qual-${idx}-title`} className="text-base font-medium">
                            Titolo o denominazione (facoltativo)
                          </Label>
                          <Input
                            id={`qual-${idx}-title`}
                            name={`qualifications.${idx}.title`}
                            type="text"
                            maxLength={MAX_QUALIFICATION_TEXT_LENGTH}
                            value={item.title}
                            onChange={(e) => updateQualification(idx, { title: e.target.value })}
                            aria-invalid={titleErr ? "true" : "false"}
                            aria-describedby={titleErr ? `qual-${idx}-title-error` : undefined}
                            className="h-12 text-base"
                          />
                          {titleErr && (
                            <p
                              id={`qual-${idx}-title-error`}
                              className="text-sm font-medium text-destructive"
                            >
                              {titleErr}
                            </p>
                          )}
                        </div>

                        <div className="grid gap-4 sm:grid-cols-2">
                          <div className="flex flex-col gap-1.5">
                            <Label
                              htmlFor={`qual-${idx}-issued_on`}
                              className="text-base font-medium"
                            >
                              Data di rilascio <span aria-hidden="true">*</span>
                            </Label>
                            <Input
                              id={`qual-${idx}-issued_on`}
                              name={`qualifications.${idx}.issued_on`}
                              type="date"
                              required
                              value={item.issued_on}
                              onChange={(e) =>
                                updateQualification(idx, { issued_on: e.target.value })
                              }
                              aria-invalid={issuedErr ? "true" : "false"}
                              aria-describedby={
                                issuedErr ? `qual-${idx}-issued_on-error` : undefined
                              }
                              className="h-12 text-base"
                            />
                            {issuedErr && (
                              <p
                                id={`qual-${idx}-issued_on-error`}
                                className="text-sm font-medium text-destructive"
                              >
                                {issuedErr}
                              </p>
                            )}
                          </div>

                          <div className="flex flex-col gap-1.5">
                            <Label
                              htmlFor={`qual-${idx}-expires_on`}
                              className="text-base font-medium"
                            >
                              Data di scadenza (facoltativa)
                            </Label>
                            <Input
                              id={`qual-${idx}-expires_on`}
                              name={`qualifications.${idx}.expires_on`}
                              type="date"
                              value={item.expires_on}
                              onChange={(e) =>
                                updateQualification(idx, { expires_on: e.target.value })
                              }
                              aria-invalid={expiresErr ? "true" : "false"}
                              aria-describedby={
                                expiresErr ? `qual-${idx}-expires_on-error` : undefined
                              }
                              className="h-12 text-base"
                            />
                            {expiresErr && (
                              <p
                                id={`qual-${idx}-expires_on-error`}
                                className="text-sm font-medium text-destructive"
                              >
                                {expiresErr}
                              </p>
                            )}
                          </div>
                        </div>
                      </fieldset>
                    );
                  })
                )}

                <Button
                  type="button"
                  variant="outline"
                  size="lg"
                  onClick={addQualification}
                  className="min-h-12 w-fit gap-2 text-base"
                >
                  <Plus className="size-4" aria-hidden="true" />
                  Aggiungi una qualifica
                </Button>
              </div>
            )}

            {/* STEP 6: Disponibilità */}
            {step === 6 && (
              <div className="flex flex-col gap-6">
                {errors.availabilities && (
                  <p className="text-sm font-medium text-destructive">{errors.availabilities}</p>
                )}

                {state.availabilities.map((item, idx) => {
                  const typeErr = errors[`availabilities.${idx}.type`];
                  const daysErr = errors[`availabilities.${idx}.schedule.weekdays`];
                  const startTimeErr = errors[`availabilities.${idx}.schedule.start_time`];
                  const endTimeErr = errors[`availabilities.${idx}.schedule.end_time`];
                  const startDateErr = errors[`availabilities.${idx}.period.start`];
                  const endDateErr = errors[`availabilities.${idx}.period.end`];
                  const minWeeksErr = errors[`availabilities.${idx}.min_weeks`];
                  const maxWeeksErr = errors[`availabilities.${idx}.max_weeks`];

                  const isTimed =
                    item.type === "day" || item.type === "night" || item.type === "hourly";

                  return (
                    <fieldset
                      key={item.id}
                      className="flex flex-col gap-5 rounded-xl border border-border p-4"
                    >
                      <legend className="px-1 text-base font-bold">Disponibilità {idx + 1}</legend>
                      {state.availabilities.length > 1 && (
                        <div className="flex justify-end">
                          <Button
                            type="button"
                            variant="destructive"
                            size="sm"
                            onClick={() => removeAvailability(idx)}
                            aria-label={`Rimuovi disponibilità ${idx + 1}`}
                            className="min-h-10 gap-1.5"
                          >
                            <Trash2 className="size-4" aria-hidden="true" />
                            Rimuovi
                          </Button>
                        </div>
                      )}

                      <fieldset
                        aria-describedby={typeErr ? `avail-${idx}-type-error` : undefined}
                        className="flex flex-col gap-2"
                      >
                        <legend className="text-base font-medium">
                          Tipo di assistenza <span aria-hidden="true">*</span>
                        </legend>
                        <div className="grid gap-2.5 sm:grid-cols-2">
                          {AVAILABILITY_TYPE_OPTIONS.map((opt) => {
                            const radioId = `avail-${idx}-type-${opt.value}`;
                            const hintId = `${radioId}-hint`;
                            return (
                              <div
                                key={opt.value}
                                className="flex min-h-12 flex-col gap-1 rounded-lg border border-input p-3 has-[:checked]:border-brand has-[:checked]:bg-brand/10"
                              >
                                <div className="flex items-center gap-2.5">
                                  <input
                                    id={radioId}
                                    name={`availabilities.${idx}.type`}
                                    type="radio"
                                    value={opt.value}
                                    checked={item.type === opt.value}
                                    onChange={() =>
                                      updateAvailability(idx, {
                                        type: opt.value as AvailabilityType,
                                      })
                                    }
                                    aria-describedby={hintId}
                                    className="size-5 shrink-0 accent-brand"
                                  />
                                  <label
                                    htmlFor={radioId}
                                    className="cursor-pointer text-base font-medium"
                                  >
                                    {opt.label}
                                  </label>
                                </div>
                                <p id={hintId} className="pl-7 text-xs text-muted-foreground">
                                  {opt.hint}
                                </p>
                              </div>
                            );
                          })}
                        </div>
                        {typeErr && (
                          <p
                            id={`avail-${idx}-type-error`}
                            className="text-sm font-medium text-destructive"
                          >
                            {typeErr}
                          </p>
                        )}
                      </fieldset>

                      <fieldset
                        aria-describedby={daysErr ? `avail-${idx}-days-error` : undefined}
                        className="flex flex-col gap-2.5"
                      >
                        <legend className="text-base font-medium">
                          Giorni della settimana <span aria-hidden="true">*</span>
                        </legend>
                        <div className="flex flex-wrap gap-2">
                          <Button
                            type="button"
                            variant="ghost"
                            size="sm"
                            onClick={() => updateAvailability(idx, { weekdays: [1, 2, 3, 4, 5] })}
                            aria-label={`Lun–Ven, da lunedì a venerdì, per disponibilità ${idx + 1}`}
                            className="min-h-9 text-xs"
                          >
                            Lun–Ven
                          </Button>
                          <Button
                            type="button"
                            variant="ghost"
                            size="sm"
                            onClick={() =>
                              updateAvailability(idx, { weekdays: [1, 2, 3, 4, 5, 6, 7] })
                            }
                            aria-label={`Tutti i giorni per disponibilità ${idx + 1}`}
                            className="min-h-9 text-xs"
                          >
                            Tutti i giorni
                          </Button>
                        </div>
                        <div className="flex flex-wrap gap-2">
                          {WEEKDAY_OPTIONS.map((day) => (
                            <label
                              key={day.value}
                              htmlFor={`avail-${idx}-day-${day.value}`}
                              className="flex min-h-11 cursor-pointer items-center gap-2 rounded-lg border border-input px-3 py-1.5 text-sm font-medium has-[:checked]:border-brand has-[:checked]:bg-brand/10"
                            >
                              <input
                                id={`avail-${idx}-day-${day.value}`}
                                name={`availabilities.${idx}.weekdays`}
                                type="checkbox"
                                checked={item.weekdays.includes(day.value)}
                                onChange={() => toggleAvailabilityWeekday(idx, day.value)}
                                aria-invalid={daysErr ? "true" : "false"}
                                className="size-4 accent-brand"
                              />
                              <span>{day.full}</span>
                            </label>
                          ))}
                        </div>
                        {daysErr && (
                          <p
                            id={`avail-${idx}-days-error`}
                            className="text-sm font-medium text-destructive"
                          >
                            {daysErr}
                          </p>
                        )}
                      </fieldset>

                      {item.type === "live_in" && (
                        <p className="rounded-lg bg-muted/50 px-3.5 py-2.5 text-sm text-muted-foreground">
                          Per la convivenza non è necessario indicare orari di inizio o fine.
                        </p>
                      )}

                      {isTimed && (
                        <div className="flex flex-col gap-2">
                          {item.type === "night" && (
                            <p className="text-sm text-muted-foreground">
                              Per i turni notturni puoi indicare anche un orario di fine dopo la
                              mezzanotte (es. 22:00 – 06:00).
                            </p>
                          )}
                          <div className="grid gap-4 sm:grid-cols-2">
                            <div className="flex flex-col gap-1.5">
                              <Label
                                htmlFor={`avail-${idx}-start_time`}
                                className="text-base font-medium"
                              >
                                Orario di inizio <span aria-hidden="true">*</span>
                              </Label>
                              <Input
                                id={`avail-${idx}-start_time`}
                                name={`availabilities.${idx}.start_time`}
                                type="time"
                                required
                                value={item.start_time}
                                onChange={(e) =>
                                  updateAvailability(idx, { start_time: e.target.value })
                                }
                                aria-invalid={startTimeErr ? "true" : "false"}
                                aria-describedby={
                                  startTimeErr ? `avail-${idx}-start_time-error` : undefined
                                }
                                className="h-12 text-base"
                              />
                              {startTimeErr && (
                                <p
                                  id={`avail-${idx}-start_time-error`}
                                  className="text-sm font-medium text-destructive"
                                >
                                  {startTimeErr}
                                </p>
                              )}
                            </div>

                            <div className="flex flex-col gap-1.5">
                              <Label
                                htmlFor={`avail-${idx}-end_time`}
                                className="text-base font-medium"
                              >
                                Orario di fine <span aria-hidden="true">*</span>
                              </Label>
                              <Input
                                id={`avail-${idx}-end_time`}
                                name={`availabilities.${idx}.end_time`}
                                type="time"
                                required
                                value={item.end_time}
                                onChange={(e) =>
                                  updateAvailability(idx, { end_time: e.target.value })
                                }
                                aria-invalid={endTimeErr ? "true" : "false"}
                                aria-describedby={
                                  endTimeErr ? `avail-${idx}-end_time-error` : undefined
                                }
                                className="h-12 text-base"
                              />
                              {endTimeErr && (
                                <p
                                  id={`avail-${idx}-end_time-error`}
                                  className="text-sm font-medium text-destructive"
                                >
                                  {endTimeErr}
                                </p>
                              )}
                            </div>
                          </div>
                        </div>
                      )}

                      <div className="grid gap-4 sm:grid-cols-2">
                        <div className="flex flex-col gap-1.5">
                          <Label htmlFor={`avail-${idx}-start`} className="text-base font-medium">
                            Disponibile dal <span aria-hidden="true">*</span>
                          </Label>
                          <Input
                            id={`avail-${idx}-start`}
                            name={`availabilities.${idx}.period.start`}
                            type="date"
                            required
                            value={item.start}
                            onChange={(e) => updateAvailability(idx, { start: e.target.value })}
                            aria-invalid={startDateErr ? "true" : "false"}
                            aria-describedby={startDateErr ? `avail-${idx}-start-error` : undefined}
                            className="h-12 text-base"
                          />
                          {startDateErr && (
                            <p
                              id={`avail-${idx}-start-error`}
                              className="text-sm font-medium text-destructive"
                            >
                              {startDateErr}
                            </p>
                          )}
                        </div>

                        <div className="flex flex-col gap-1.5">
                          <Label htmlFor={`avail-${idx}-end`} className="text-base font-medium">
                            Fino al (facoltativo)
                          </Label>
                          <Input
                            id={`avail-${idx}-end`}
                            name={`availabilities.${idx}.period.end`}
                            type="date"
                            value={item.end}
                            onChange={(e) => updateAvailability(idx, { end: e.target.value })}
                            aria-invalid={endDateErr ? "true" : "false"}
                            aria-describedby={endDateErr ? `avail-${idx}-end-error` : undefined}
                            className="h-12 text-base"
                          />
                          {endDateErr && (
                            <p
                              id={`avail-${idx}-end-error`}
                              className="text-sm font-medium text-destructive"
                            >
                              {endDateErr}
                            </p>
                          )}
                        </div>
                      </div>

                      <div className="grid gap-4 sm:grid-cols-2">
                        <div className="flex flex-col gap-1.5">
                          <Label
                            htmlFor={`avail-${idx}-min_weeks`}
                            className="text-base font-medium"
                          >
                            Durata minima in settimane (facoltativo)
                          </Label>
                          <Input
                            id={`avail-${idx}-min_weeks`}
                            name={`availabilities.${idx}.min_weeks`}
                            type="text"
                            inputMode="numeric"
                            value={item.min_weeks}
                            onChange={(e) => updateAvailability(idx, { min_weeks: e.target.value })}
                            aria-invalid={minWeeksErr ? "true" : "false"}
                            aria-describedby={
                              minWeeksErr ? `avail-${idx}-min_weeks-error` : undefined
                            }
                            placeholder={`1–${MAX_WEEKS}`}
                            className="h-12 text-base"
                          />
                          {minWeeksErr && (
                            <p
                              id={`avail-${idx}-min_weeks-error`}
                              className="text-sm font-medium text-destructive"
                            >
                              {minWeeksErr}
                            </p>
                          )}
                        </div>

                        <div className="flex flex-col gap-1.5">
                          <Label
                            htmlFor={`avail-${idx}-max_weeks`}
                            className="text-base font-medium"
                          >
                            Durata massima in settimane (facoltativo)
                          </Label>
                          <Input
                            id={`avail-${idx}-max_weeks`}
                            name={`availabilities.${idx}.max_weeks`}
                            type="text"
                            inputMode="numeric"
                            value={item.max_weeks}
                            onChange={(e) => updateAvailability(idx, { max_weeks: e.target.value })}
                            aria-invalid={maxWeeksErr ? "true" : "false"}
                            aria-describedby={
                              maxWeeksErr ? `avail-${idx}-max_weeks-error` : undefined
                            }
                            placeholder={`1–${MAX_WEEKS}`}
                            className="h-12 text-base"
                          />
                          {maxWeeksErr && (
                            <p
                              id={`avail-${idx}-max_weeks-error`}
                              className="text-sm font-medium text-destructive"
                            >
                              {maxWeeksErr}
                            </p>
                          )}
                        </div>
                      </div>
                    </fieldset>
                  );
                })}

                <Button
                  type="button"
                  variant="outline"
                  size="lg"
                  onClick={addAvailability}
                  className="min-h-12 w-fit gap-2 text-base"
                >
                  <Plus className="size-4" aria-hidden="true" />
                  Aggiungi un&apos;altra disponibilità
                </Button>
              </div>
            )}

            {/* STEP 7: Abitudini, presentazione e privacy */}
            {step === 7 && (
              <div className="flex flex-col gap-6">
                <fieldset className="flex flex-col gap-3">
                  <legend className="text-base font-medium">Abitudini in casa</legend>
                  <label
                    htmlFor="ok_with_pets"
                    className="flex min-h-12 cursor-pointer items-center gap-3 rounded-lg border border-input px-4 py-2.5 text-base has-[:checked]:border-brand has-[:checked]:bg-brand/10"
                  >
                    <input
                      id="ok_with_pets"
                      name="ok_with_pets"
                      type="checkbox"
                      checked={state.ok_with_pets}
                      onChange={(e) =>
                        setState((prev) => ({ ...prev, ok_with_pets: e.target.checked }))
                      }
                      className="size-5 accent-brand"
                    />
                    <span>Sono disponibile a lavorare in case con animali domestici</span>
                  </label>
                  <label
                    htmlFor="smoker"
                    className="flex min-h-12 cursor-pointer items-center gap-3 rounded-lg border border-input px-4 py-2.5 text-base has-[:checked]:border-brand has-[:checked]:bg-brand/10"
                  >
                    <input
                      id="smoker"
                      name="smoker"
                      type="checkbox"
                      checked={state.smoker}
                      onChange={(e) => setState((prev) => ({ ...prev, smoker: e.target.checked }))}
                      className="size-5 accent-brand"
                    />
                    <span>Fumo</span>
                  </label>
                </fieldset>

                <div className="flex flex-col gap-2.5">
                  <Label htmlFor="cooking-style-input" className="text-base font-medium">
                    Stili di cucina che sai preparare (facoltativo)
                  </Label>
                  <p id="cooking-style-hint" className="text-sm text-muted-foreground">
                    Seleziona tra le proposte oppure aggiungi altri stili (massimo{" "}
                    {MAX_COOKING_STYLE_LENGTH} caratteri ciascuno).
                  </p>

                  <div className="flex flex-wrap gap-2">
                    {SUGGESTED_COOKING_STYLES.map((style) => {
                      const active = state.cooking_styles.some(
                        (item) => item.toLowerCase() === style.toLowerCase(),
                      );
                      return (
                        <Button
                          key={style}
                          type="button"
                          variant={active ? "default" : "outline"}
                          size="sm"
                          aria-pressed={active}
                          onClick={() => toggleSuggestedCookingStyle(style)}
                          className="min-h-10 text-sm"
                        >
                          {style}
                        </Button>
                      );
                    })}
                  </div>

                  <div className="flex gap-2">
                    <Input
                      id="cooking-style-input"
                      name="cooking_style_new"
                      type="text"
                      maxLength={MAX_COOKING_STYLE_LENGTH}
                      value={cookingInput}
                      onChange={(e) => {
                        setCookingInput(e.target.value);
                        if (cookingInputError) setCookingInputError(null);
                      }}
                      onKeyDown={(e) => {
                        if (e.nativeEvent.isComposing) return;
                        if (e.key === "Enter") {
                          e.preventDefault();
                          handleAddCookingStyle();
                        }
                      }}
                      aria-invalid={cookingInputError || errors.cooking_styles ? "true" : "false"}
                      aria-describedby={
                        cookingInputError || errors.cooking_styles
                          ? "cooking-style-hint cooking-style-error"
                          : "cooking-style-hint"
                      }
                      placeholder="Es. cucina siciliana, cucina leggera..."
                      className="h-12 text-base"
                    />
                    <Button
                      type="button"
                      variant="outline"
                      onClick={handleAddCookingStyle}
                      className="min-h-12 shrink-0 px-4 text-base"
                    >
                      Aggiungi
                    </Button>
                  </div>

                  {(cookingInputError || errors.cooking_styles) && (
                    <p id="cooking-style-error" className="text-sm font-medium text-destructive">
                      {cookingInputError ?? errors.cooking_styles}
                    </p>
                  )}

                  {state.cooking_styles.length > 0 && (
                    <ul
                      aria-label="Stili di cucina selezionati"
                      className="flex flex-wrap gap-2 pt-1"
                    >
                      {state.cooking_styles.map((style) => (
                        <li
                          key={style}
                          className="inline-flex items-center gap-1.5 rounded-full border border-brand/40 bg-brand/10 px-3 py-1 text-sm font-medium text-foreground"
                        >
                          <span>{style}</span>
                          <button
                            type="button"
                            onClick={() => removeCookingStyle(style)}
                            aria-label={`Rimuovi stile di cucina ${style}`}
                            className="inline-flex size-6 items-center justify-center rounded-full hover:bg-brand/20"
                          >
                            <X className="size-3.5" aria-hidden="true" />
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <fieldset className="flex flex-col gap-2.5">
                  <legend className="text-base font-medium">
                    Diete che sai preparare (facoltativo)
                  </legend>
                  <div className="grid gap-2 sm:grid-cols-2">
                    {DIET_OPTIONS.map((opt) => (
                      <label
                        key={opt.value}
                        htmlFor={`diet-${opt.value}`}
                        className="flex min-h-11 cursor-pointer items-center gap-2.5 rounded-lg border border-input px-3.5 py-2 text-base has-[:checked]:border-brand has-[:checked]:bg-brand/10"
                      >
                        <input
                          id={`diet-${opt.value}`}
                          name="diets_handled"
                          type="checkbox"
                          checked={state.diets_handled.includes(opt.value)}
                          onChange={() => toggleDiet(opt.value)}
                          className="size-5 accent-brand"
                        />
                        <span>{opt.label}</span>
                      </label>
                    ))}
                  </div>
                </fieldset>

                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="bio" className="text-base font-medium">
                    Presentazione libera (facoltativa)
                  </Label>
                  <p id="bio-hint" className="text-sm text-muted-foreground">
                    Racconta il tuo stile di lavoro, le esperienze più significative e le attività
                    che svolgi volentieri (massimo {MAX_BIO_LENGTH} caratteri).
                  </p>
                  <textarea
                    id="bio"
                    name="bio"
                    rows={5}
                    maxLength={MAX_BIO_LENGTH}
                    value={state.bio}
                    onChange={(e) => {
                      setState((prev) => ({ ...prev, bio: e.target.value }));
                      clearFieldError("bio");
                    }}
                    aria-invalid={errors.bio ? "true" : "false"}
                    aria-describedby={errors.bio ? "bio-hint bio-error" : "bio-hint"}
                    className="w-full rounded-lg border border-input bg-transparent px-3 py-2.5 text-base transition-colors outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 aria-invalid:border-destructive aria-invalid:ring-3 aria-invalid:ring-destructive/20"
                  />
                  <div className="flex items-center justify-between gap-2 text-sm text-muted-foreground">
                    <span>
                      {state.bio.length} / {MAX_BIO_LENGTH} caratteri
                    </span>
                  </div>
                  {errors.bio && (
                    <p id="bio-error" className="text-sm font-medium text-destructive">
                      {errors.bio}
                    </p>
                  )}
                </div>

                <div className="flex flex-col gap-3 rounded-xl border border-border bg-muted/30 p-4">
                  <h3 className="text-base font-bold">Informativa sulla privacy</h3>
                  <ul
                    id="privacy-notice"
                    className="list-disc space-y-1.5 pl-5 text-base text-foreground"
                  >
                    <li>
                      Usiamo i dati di questo modulo per valutare la tua candidatura e proporti a
                      famiglie che cercano assistenza.
                    </li>
                    <li>
                      Li vedono i nostri operatori. Alla famiglia a cui ti proponiamo comunichiamo
                      solo il tuo nome e la tua disponibilità.
                    </li>
                    <li>
                      Per confrontare il tuo profilo con le richieste usiamo anche un servizio di
                      intelligenza artificiale, che non riceve nome, cognome, indirizzo, email o
                      telefono. La scelta finale è sempre di una persona.
                    </li>
                    <li>
                      Se la candidatura non viene accettata, cancelliamo i dati dopo 6 mesi. Puoi
                      chiederci in ogni momento di vederli, correggerli o cancellarli.
                    </li>
                  </ul>
                  <label
                    htmlFor="privacy_accepted"
                    className="flex min-h-12 cursor-pointer items-start gap-3 text-base"
                  >
                    <input
                      id="privacy_accepted"
                      name="privacy_accepted"
                      type="checkbox"
                      required
                      checked={state.privacy_accepted}
                      onChange={(e) => {
                        setState((prev) => ({ ...prev, privacy_accepted: e.target.checked }));
                        clearFieldError("privacy_accepted");
                      }}
                      aria-invalid={errors.privacy_accepted ? "true" : "false"}
                      aria-describedby={
                        errors.privacy_accepted
                          ? "privacy-notice privacy_accepted-error"
                          : "privacy-notice"
                      }
                      className="mt-1 size-5 shrink-0 accent-brand"
                    />
                    <span>
                      Ho letto e accetto l&apos;informativa sulla privacy per il trattamento dei
                      miei dati personali ai fini della candidatura.{" "}
                      <span aria-hidden="true">*</span>
                    </span>
                  </label>
                  {errors.privacy_accepted && (
                    <p
                      id="privacy_accepted-error"
                      className="pl-8 text-sm font-medium text-destructive"
                    >
                      {errors.privacy_accepted}
                    </p>
                  )}
                </div>
              </div>
            )}

            {/* STEP 8: Riepilogo */}
            {step === 8 && (
              <SummaryStep state={state} skillLabels={skillMap} onEditStep={goToStep} />
            )}

            {/* Navigation buttons */}
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-5">
              {step > 1 ? (
                <Button
                  type="button"
                  variant="outline"
                  size="lg"
                  onClick={handleBack}
                  disabled={isSubmitting}
                  className="min-h-12 gap-2 px-5 text-base"
                >
                  <ArrowLeft className="size-4" aria-hidden="true" />
                  Indietro
                </Button>
              ) : (
                <span />
              )}

              {step < 8 ? (
                <Button type="submit" size="lg" className="min-h-12 gap-2 px-6 text-base">
                  Avanti
                  <ArrowRight className="size-4" aria-hidden="true" />
                </Button>
              ) : (
                <Button
                  type="submit"
                  size="lg"
                  disabled={isSubmitting}
                  className="min-h-12 gap-2 px-6 text-base"
                >
                  {isSubmitting ? (
                    <>
                      <Loader2 className="size-4 animate-spin" aria-hidden="true" />
                      Invio in corso...
                    </>
                  ) : (
                    <>
                      <Send className="size-4" aria-hidden="true" />
                      Invia candidatura
                    </>
                  )}
                </Button>
              )}
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}

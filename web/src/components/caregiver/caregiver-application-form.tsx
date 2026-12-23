"use client";

import Link from "next/link";
import {
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
  type FormEvent,
} from "react";
import { AlertCircle, Eye, EyeOff, Languages, Send } from "lucide-react";

import { FORM_PANEL_CLASS, FormActions } from "@/components/form/form-actions";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  api,
  extractFieldErrors,
  extractProblemMessage,
  toApiError,
  unwrap,
} from "@/lib/api/client";
import { LOCALES, TranslatorContext, useTranslator, type Locale } from "@/lib/i18n/context";
import { LOCALE_NAMES, translator as translatorFor } from "@/lib/i18n/translator";

import {
  MAX_NAME_LENGTH,
  MAX_PASSWORD_LENGTH,
  MIN_PASSWORD_LENGTH,
  buildCaregiverApplicationPayload,
  createInitialFormState,
  errorLabelForKey,
  fieldIdForErrorKey,
  normalizeServerFieldErrors,
  stepForErrorKey,
  validateAllSteps,
  validateStep,
  type CaregiverFormState,
  type ValidationErrors,
} from "./form-state";
import {
  APPLICATION_STEPS,
  GENDER_OPTIONS,
  type CaregiverSummary,
  type Gender,
  type StepNumber,
} from "./labels";
import { CaregiverStepFields, useCaregiverFields } from "./caregiver-fields";
import { ConfirmationView, SummaryStep } from "./step-summary";
import { clearCaregiverDraft, loadCaregiverDraft, saveCaregiverDraft } from "./storage";

const subscribeToNothing = () => () => {};

/** The saved answers live in sessionStorage, so the form renders only in the browser. */
export function CaregiverApplicationForm() {
  const isBrowser = useSyncExternalStore(
    subscribeToNothing,
    () => true,
    () => false,
  );
  // Chosen by hand, kept only on this screen: never guessed, saved or sent (#106).
  const [locale, setLocale] = useState<Locale>("it");
  const translator = useMemo(() => translatorFor(locale), [locale]);
  if (!isBrowser) return <p role="status">Prepariamo il modulo...</p>;
  return (
    <TranslatorContext value={translator}>
      <div lang={locale} className="flex flex-1 flex-col">
        <LanguagePicker locale={locale} onChange={setLocale} />
        <ApplicationForm />
      </div>
    </TranslatorContext>
  );
}

function LanguagePicker({
  locale,
  onChange,
}: {
  locale: Locale;
  onChange: (locale: Locale) => void;
}) {
  const id = useId();
  return (
    <div className="flex items-center justify-end gap-2 py-1">
      <label htmlFor={id} className="flex items-center gap-2 text-base">
        <Languages className="size-5 text-brand" aria-hidden="true" />
        Language / Lingua
      </label>
      <select
        id={id}
        value={locale}
        onChange={(event) => onChange(event.target.value as Locale)}
        className="h-11 rounded-lg border border-input bg-background px-2 text-base font-bold"
      >
        {LOCALES.map((item) => (
          <option key={item} value={item} lang={item}>
            {LOCALE_NAMES[item]}
          </option>
        ))}
      </select>
    </div>
  );
}

function ApplicationForm() {
  const translator = useTranslator();
  const { t, label, message } = translator;
  const [saved, setSaved] = useState(loadCaregiverDraft);
  const [step, setStep] = useState<StepNumber>(saved?.step ?? 1);
  const [state, setState] = useState<CaregiverFormState>(
    () => saved?.state ?? createInitialFormState(),
  );
  const [errors, setErrors] = useState<ValidationErrors>({});
  const [formBannerError, setFormBannerError] = useState<string | null>(null);
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submittedSummary, setSubmittedSummary] = useState<CaregiverSummary | null>(null);
  const [errorFocusTick, setErrorFocusTick] = useState(0);

  const submittingRef = useRef(false);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const errorSummaryRef = useRef<HTMLDivElement>(null);
  const pendingFocusIdRef = useRef<string | null>(null);
  const hasMountedRef = useRef(false);

  const fields = useCaregiverFields({ state, setState, errors, setErrors });
  const { clearFieldError, addTypedCookingStyle, skillMap } = fields;

  // Keep the answers across reloads. An untouched form leaves nothing behind.
  const touchedRef = useRef(saved !== null);
  const firstStateRef = useRef(state);
  useEffect(() => {
    if (submittedSummary) return;
    if (state !== firstStateRef.current || step !== 1) touchedRef.current = true;
    if (touchedRef.current) saveCaregiverDraft({ step, state });
  }, [step, state, submittedSummary]);

  function handleStartOver() {
    const empty = createInitialFormState();
    clearCaregiverDraft();
    touchedRef.current = false;
    firstStateRef.current = empty;
    setSaved(null);
    setState(empty);
    setErrors({});
    setFormBannerError(null);
    setStep(1);
  }

  useEffect(() => {
    if (!hasMountedRef.current) {
      hasMountedRef.current = true;
      return;
    }
    // Every step starts from the top of the page, whatever the last one was scrolled to.
    document.documentElement.scrollTop = 0;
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
    headingRef.current?.focus({ preventScroll: true });
  }, [step, submittedSummary]);

  useEffect(() => {
    if (errorFocusTick > 0) {
      errorSummaryRef.current?.focus();
    }
  }, [errorFocusTick]);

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
    if (step === 7 && !addTypedCookingStyle()) {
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

  const currentStepDef = APPLICATION_STEPS[step - 1];
  const errorEntries = Object.entries(errors);
  const showErrorSummary = Boolean(formBannerError) || errorEntries.length > 0;

  if (submittedSummary) {
    return (
      <div className="flex flex-col gap-6">
        <header className="flex flex-col gap-2">
          <h1 ref={headingRef} tabIndex={-1} className="text-3xl font-bold text-brand outline-none">
            {t("Candidatura badante")}
          </h1>
        </header>
        <ConfirmationView summary={submittedSummary} />
      </div>
    );
  }

  return (
    <div className="flex flex-1 flex-col gap-4 sm:gap-5">
      <header className="flex items-center justify-between gap-3">
        <Link
          href="/"
          className="inline-flex min-h-11 items-center text-lg font-bold text-brand underline-offset-4 hover:underline"
        >
          prontoBadante
        </Link>
        <h1 className="text-base font-bold whitespace-nowrap text-foreground sm:text-2xl">
          {t("Candidatura badante")}
        </h1>
      </header>

      <nav aria-label={t("Avanzamento candidatura")} className="flex flex-col gap-2">
        <p className="text-base font-bold text-foreground">
          {t("Passo {step} di {total}", { step, total: APPLICATION_STEPS.length })}:{" "}
          {label(currentStepDef.shortTitle)}
        </p>
        <progress
          value={step}
          max={APPLICATION_STEPS.length}
          aria-label={t("Avanzamento: passo {step} di {total}", {
            step,
            total: APPLICATION_STEPS.length,
          })}
          className="h-2 w-full overflow-hidden rounded-full accent-brand [&::-moz-progress-bar]:bg-brand [&::-webkit-progress-bar]:bg-muted [&::-webkit-progress-value]:bg-brand"
        />
      </nav>

      {saved && (
        <div
          role="status"
          className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-brand/40 bg-brand/5 px-3 py-2"
        >
          <p className="text-base leading-snug">
            {t(
              "Abbiamo conservato le tue risposte. Per sicurezza la password va scritta di nuovo.",
            )}
          </p>
          <Button
            type="button"
            variant="outline"
            onClick={handleStartOver}
            className="min-h-11 text-base"
          >
            {t("Cancella tutto e ricomincia")}
          </Button>
        </div>
      )}

      <div className={FORM_PANEL_CLASS}>
        <div className="mb-5 flex flex-col gap-1">
          <h2
            ref={headingRef}
            tabIndex={-1}
            className="text-2xl leading-tight font-extrabold text-balance text-foreground outline-none"
          >
            {label(currentStepDef.title)}
          </h2>
          <p className="text-base text-muted-foreground">{label(currentStepDef.description)}</p>
        </div>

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
                  {formBannerError
                    ? message(formBannerError)
                    : t("Controlla i campi evidenziati per continuare.")}
                </p>
                {errorEntries.length > 0 && (
                  <ul className="list-disc space-y-1 pl-5 text-base">
                    {errorEntries.map(([key, error]) => {
                      const targetStep = stepForErrorKey(key);
                      const stepSuffix =
                        targetStep !== step && targetStep < 8
                          ? ` (${t("Passo {step}", { step: targetStep })})`
                          : "";
                      return (
                        <li key={key}>
                          <button
                            type="button"
                            onClick={() => navigateToErrorField(key)}
                            className="text-left underline underline-offset-2 hover:text-destructive/80"
                          >
                            <strong>
                              {errorLabelForKey(key, translator)}
                              {stepSuffix}:
                            </strong>{" "}
                            {message(error)}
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

        <form onSubmit={handleFormSubmit} noValidate className="flex flex-1 flex-col gap-6">
          {/* STEP 1: Dati personali */}
          {step === 1 && (
            <div className="flex flex-col gap-5">
              <div className="grid gap-5 sm:grid-cols-2">
                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="first_name" className="text-base font-medium">
                    {t("Nome")} <span aria-hidden="true">*</span>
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
                    <p id="first_name-error" className="text-base font-medium text-destructive">
                      {message(errors.first_name)}
                    </p>
                  )}
                </div>

                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="last_name" className="text-base font-medium">
                    {t("Cognome")} <span aria-hidden="true">*</span>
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
                    <p id="last_name-error" className="text-base font-medium text-destructive">
                      {message(errors.last_name)}
                    </p>
                  )}
                </div>
              </div>

              <div className="flex flex-col gap-1.5">
                <Label htmlFor="birth_date" className="text-base font-medium">
                  {t("Data di nascita")} <span aria-hidden="true">*</span>
                </Label>
                <p id="birth_date-hint" className="text-base text-muted-foreground">
                  {t("Per candidarti devi avere almeno 18 anni.")}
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
                  <p id="birth_date-error" className="text-base font-medium text-destructive">
                    {message(errors.birth_date)}
                  </p>
                )}
              </div>

              <fieldset
                aria-describedby={errors.gender ? "gender-hint gender-error" : "gender-hint"}
                className="flex flex-col gap-2"
              >
                <legend className="text-base font-medium">
                  {t("Genere")} <span aria-hidden="true">*</span>
                </legend>
                <p id="gender-hint" className="text-base text-muted-foreground">
                  {t("Usato solo quando una famiglia esprime una preferenza per la cura intima.")}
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
                      <span>{label(option.label)}</span>
                    </label>
                  ))}
                </div>
                {errors.gender && (
                  <p id="gender-error" className="text-base font-medium text-destructive">
                    {message(errors.gender)}
                  </p>
                )}
              </fieldset>

              <div className="flex flex-col gap-1.5">
                <Label htmlFor="email" className="text-base font-medium">
                  {t("Email")} <span aria-hidden="true">*</span>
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
                  placeholder={t("nome.cognome@example.org")}
                  className="h-12 text-base"
                />
                {errors.email && (
                  <p id="email-error" className="text-base font-medium text-destructive">
                    {message(errors.email)}
                  </p>
                )}
              </div>

              <div className="flex flex-col gap-1.5">
                <Label htmlFor="phone" className="text-base font-medium">
                  {t("Telefono")} <span aria-hidden="true">*</span>
                </Label>
                <p id="phone-hint" className="text-base text-muted-foreground">
                  {t("Inserisci un numero valido (da 6 a 20 cifre o spazi, es. +39 333 1234567).")}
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
                  <p id="phone-error" className="text-base font-medium text-destructive">
                    {message(errors.phone)}
                  </p>
                )}
              </div>

              <div className="flex flex-col gap-1.5">
                <Label htmlFor="password" className="text-base font-medium">
                  {t("Password")} <span aria-hidden="true">*</span>
                </Label>
                <p id="password-hint" className="text-base text-muted-foreground">
                  {t(
                    "Almeno {min} caratteri (massimo {max}). Ti servirà per accedere al tuo profilo.",
                    { min: MIN_PASSWORD_LENGTH, max: MAX_PASSWORD_LENGTH },
                  )}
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
                    aria-label={showPassword ? t("Nascondi password") : t("Mostra password")}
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
                  <p id="password-error" className="text-base font-medium text-destructive">
                    {message(errors.password)}
                  </p>
                )}
              </div>
            </div>
          )}

          {step > 1 && step < 8 && <CaregiverStepFields step={step} fields={fields} />}

          {/* STEP 8: Riepilogo */}
          {step === 8 && <SummaryStep state={state} skillLabels={skillMap} onEditStep={goToStep} />}

          <FormActions
            submitLabel={
              step < 8
                ? t("Avanti")
                : isSubmitting
                  ? t("Invio in corso...")
                  : t("Invia candidatura")
            }
            submitIcon={
              step < 8 ? undefined : <Send className="hidden size-5 sm:block" aria-hidden="true" />
            }
            onBack={step > 1 ? handleBack : undefined}
            disabled={isSubmitting}
          />
        </form>
      </div>
    </div>
  );
}

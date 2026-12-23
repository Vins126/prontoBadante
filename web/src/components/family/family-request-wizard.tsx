"use client";

import Link from "next/link";
import { useEffect, useRef, useState, useSyncExternalStore, type FormEvent } from "react";
import { CheckCircle2, Clock, Info, Pencil, Phone, Send } from "lucide-react";

import { formatPlace } from "@/components/address/address";
import { FORM_PANEL_CLASS, FormActions } from "@/components/form/form-actions";
import { timesForCareType } from "@/components/form/schedule-times";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { api, extractFieldErrors, toApiError, unwrap } from "@/lib/api/client";

import { ContinueLaterScreen, ResumeScreen } from "./continue-later-screen";
import {
  STEP_SUMMARY_TITLE,
  labelForCareType,
  labelForDiet,
  labelForIntimateCare,
  labelForLanguage,
  labelForNeed,
  labelForRelationship,
  labelForWeekday,
} from "./labels";
import { PhoneCallbackScreen } from "./phone-callback-screen";
import { HEADING_CLASS, QuestionStep, focusFirstError } from "./question-steps";
import { withSuggestedAnswers } from "./suggested-answers";
import {
  clearFamilyDraft,
  deleteKeptFamilyDraft,
  keepFamilyDraft,
  loadFamilyDraft,
  loadKeptFamilyDraft,
  saveFamilyDraft,
} from "./storage";
import {
  DEFAULT_DRAFT,
  type CareRequestCreated,
  type CareRequestIn,
  type FamilyFormDraft,
  type StepId,
  type StoredWizardState,
} from "./types";
import {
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

const subscribeToNothing = () => () => {};

/** An operator fills in the form for a person on the phone. Nothing is saved in the browser. */
export interface AssistedForm {
  draft: FamilyFormDraft;
  send: (body: CareRequestIn) => Promise<CareRequestCreated>;
  onSent: (created: CareRequestCreated) => void;
}

/** The saved answers live in the browser, so the questions render only in the browser. */
export function FamilyRequestWizard({ assisted }: { assisted?: AssistedForm }) {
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
  return <WizardForm assisted={assisted} />;
}

function WizardForm({ assisted }: { assisted?: AssistedForm }) {
  const [saved] = useState(() => (assisted ? null : loadFamilyDraft()));
  const [draft, setDraft] = useState<FamilyFormDraft>(() =>
    withSuggestedAnswers(assisted?.draft ?? saved?.draft ?? DEFAULT_DRAFT, todayInRomeIso()),
  );
  const [step, setStep] = useState<StepId>(saved?.step ?? "relationship");
  const [kept, setKept] = useState(saved?.kept ?? false);
  // Answers saved for later: offered only to a tab that has none of its own.
  const [resumable, setResumable] = useState<StoredWizardState | null>(() =>
    saved || assisted ? null : loadKeptFamilyDraft(),
  );
  const [showPhoneCallback, setShowPhoneCallback] = useState(false);
  const [callbackSent, setCallbackSent] = useState(false);
  const [showContinueLater, setShowContinueLater] = useState(false);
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
  const errorAlertRef = useRef<HTMLDivElement>(null);

  const activeSteps = getActiveSteps(draft);
  const currentStepIndex = Math.max(0, activeSteps.indexOf(step));
  const totalSteps = activeSteps.length;
  const todayIso = todayInRomeIso();

  // Persist draft and current step on every change.
  useEffect(() => {
    if (assisted || submitted || resumable) return;
    saveFamilyDraft({ version: 1, step, draft, kept });
  }, [assisted, draft, step, kept, submitted, resumable]);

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
    // Every question starts from the top of the page, whatever the last one was scrolled to.
    document.documentElement.scrollTop = 0;
    if (!showPhoneCallback && !showContinueLater) {
      stepHeadingRef.current?.focus({ preventScroll: true });
    }
  }, [step, showPhoneCallback, showContinueLater, resumable, submitted]);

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

  function handleCallbackSent(firstName: string, phone: string) {
    setDraft((prev) => ({
      ...prev,
      requesterFirstName: firstName,
      requesterPhone: phone,
      prefersPhoneCall: true,
    }));
    setCallbackSent(true);
  }

  function handleResume(state: StoredWizardState) {
    setDraft(withSuggestedAnswers(state.draft, todayIso));
    setStep(state.step);
    setKept(true);
    setResumable(null);
  }

  function handleKeep(): boolean {
    const done = keepFamilyDraft({ version: 1, step, draft });
    setKept(done);
    return done;
  }

  function handleDeleteKept() {
    deleteKeptFamilyDraft();
    setKept(false);
    setResumable(null);
    setShowContinueLater(false);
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
      if (assisted) {
        assisted.onSent(await assisted.send(payload));
        return;
      }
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
    setKept(false);
  }

  if (resumable) {
    return <ResumeScreen onResume={() => handleResume(resumable)} onDelete={handleDeleteKept} />;
  }

  const continueLaterButton = !assisted && (
    <Button
      type="button"
      variant="ghost"
      onClick={() => {
        setErrors({});
        setShowContinueLater(true);
      }}
      className="min-h-11 self-start px-2 text-base font-bold text-brand underline underline-offset-4 hover:bg-accent hover:text-brand"
    >
      <Clock className="size-5" aria-hidden="true" />
      {kept ? "Risposte salvate" : "Continua più tardi"}
    </Button>
  );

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
    <div className="flex flex-1 flex-col gap-4 sm:gap-5">
      <div className="flex flex-col gap-2">
        <div className="flex min-h-11 items-center justify-between gap-3">
          <p className="text-base font-bold whitespace-nowrap text-foreground" aria-live="polite">
            {showPhoneCallback
              ? "Telefonata"
              : showContinueLater
                ? "Continua più tardi"
                : step === "summary"
                  ? "Riepilogo"
                  : `Domanda ${currentStepIndex + 1} di ${totalSteps}`}
          </p>
          {!assisted && !showPhoneCallback && !showContinueLater && (
            <Button
              type="button"
              variant="ghost"
              onClick={() => {
                setErrors({});
                setShowPhoneCallback(true);
              }}
              className="min-h-11 rounded-full bg-accent px-3 sm:px-4 text-base font-bold text-brand hover:bg-accent hover:text-brand hover:underline"
            >
              <Phone className="size-5" aria-hidden="true" />
              Chiamatemi
            </Button>
          )}
        </div>

        <progress
          value={currentStepIndex + 1}
          max={totalSteps}
          aria-label="Avanzamento del questionario"
          className="h-2 w-full overflow-hidden rounded-full [&::-moz-progress-bar]:bg-brand [&::-webkit-progress-bar]:bg-muted [&::-webkit-progress-value]:bg-brand"
        />

        {!assisted && draft.prefersPhoneCall && !showPhoneCallback && (
          <div
            role="note"
            aria-label={callbackSent ? "Ti chiamiamo noi" : "Richiesta non ancora inviata"}
            className="flex items-start gap-2 rounded-xl border border-amber-700/40 bg-amber-50 px-3 py-2 text-base leading-snug text-foreground"
          >
            <Info className="mt-0.5 size-5 shrink-0 text-amber-800" aria-hidden="true" />
            <p>
              {callbackSent ? (
                "Ti chiamiamo noi. Se rispondi alle domande e invii, l'operatore avrà già tutto."
              ) : (
                <>
                  Preferisci una telefonata. La richiesta{" "}
                  <strong>non è ancora stata inviata</strong>: rispondi alle altre domande.
                </>
              )}
            </p>
          </div>
        )}
      </div>

      <div className={FORM_PANEL_CLASS}>
        {showPhoneCallback ? (
          <PhoneCallbackScreen
            initialFirstName={draft.requesterFirstName}
            initialPhone={draft.requesterPhone}
            onSent={handleCallbackSent}
            onClose={() => setShowPhoneCallback(false)}
          />
        ) : showContinueLater ? (
          <ContinueLaterScreen
            kept={kept}
            onKeep={handleKeep}
            onDelete={handleDeleteKept}
            onClose={() => setShowContinueLater(false)}
          />
        ) : step === "summary" ? (
          <form onSubmit={handleFinalSubmit} noValidate className="flex flex-1 flex-col gap-5">
            <div className="flex flex-col gap-2">
              <h2 ref={stepHeadingRef} tabIndex={-1} className={HEADING_CLASS}>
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
                  <div
                    key={stepId}
                    className="grid gap-x-4 gap-y-1 p-3 grid-cols-[minmax(0,1fr)_auto] sm:p-4"
                  >
                    <dt className="text-base font-bold text-foreground">
                      {STEP_SUMMARY_TITLE[stepId]}
                    </dt>
                    <dd className="text-base leading-snug break-words text-muted-foreground">
                      {renderSummaryValue(stepId, draft)}
                    </dd>
                    <dd className="col-start-2 row-span-2 row-start-1">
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

            {continueLaterButton}
            <FormActions
              submitLabel={isSubmitting ? "Invio in corso..." : "Invia richiesta"}
              submitIcon={<Send className="hidden size-5 sm:block" aria-hidden="true" />}
              onBack={handleBack}
              disabled={isSubmitting}
            />
          </form>
        ) : (
          <form onSubmit={handleNext} noValidate className="flex flex-1 flex-col gap-5">
            <QuestionStep
              step={step}
              draft={draft}
              errors={errors}
              todayIso={todayIso}
              headingRef={stepHeadingRef}
              updateDraft={updateDraft}
            />
            {continueLaterButton}
            <FormActions
              submitLabel={returnToSummary ? "Salva" : "Avanti"}
              onBack={currentStepIndex > 0 || returnToSummary ? handleBack : undefined}
            />
          </form>
        )}
      </div>
    </div>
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
    case "habits":
      return (
        [
          draft.diet.map(labelForDiet).join(", "),
          draft.cookingHabits.trim(),
          draft.religiousPracticesToRespect.trim(),
        ]
          .filter(Boolean)
          .join(" · ") || "Nessuna"
      );
    case "home":
      return [
        draft.petsAtHome ? "Ci sono animali" : "Nessun animale",
        draft.smokingOk ? "va bene chi fuma" : "meglio chi non fuma",
        draft.needsDriver ? "serve saper guidare" : "non serve guidare",
      ].join(", ");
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

"use client";

/** Steps 2-7 of the caregiver form, shared by the application and by the caregiver's own page. */
import { useMemo, useState, type Dispatch, type SetStateAction } from "react";
import { Loader2, Plus, Trash2, X } from "lucide-react";

import { AddressPicker } from "@/components/address/address-picker";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, extractProblemMessage, unwrap, useApi } from "@/lib/api/client";
import { useTranslator } from "@/lib/i18n/context";

import { AvailabilityStep } from "./availability-step";
import {
  MAX_BIO_LENGTH,
  MAX_COOKING_STYLE_LENGTH,
  MAX_DISTANCE_KM,
  MAX_QUALIFICATION_TEXT_LENGTH,
  MAX_YEARS_EXPERIENCE,
  createEmptyAvailability,
  createEmptyLanguage,
  createEmptyQualification,
  hasNul,
  type AvailabilityDraft,
  type CaregiverFormState,
  type LanguageDraft,
  type QualificationDraft,
  type ValidationErrors,
  withSuggestedAvailability,
} from "./form-state";
import {
  DIET_OPTIONS,
  LANGUAGE_LEVEL_OPTIONS,
  languageOptions,
  QUALIFICATION_TYPE_OPTIONS,
  SUGGESTED_COOKING_STYLES,
  type Diet,
  type LanguageLevel,
  type QualificationType,
  type Skill,
  type SkillOut,
  type StepNumber,
} from "./labels";
import { MunicipalityCombobox } from "./municipality-combobox";

/** Italian is the text that counts; a translation waits for a native speaker and a lawyer. */
const PRIVACY_TEXTS = [
  "Usiamo i dati di questo modulo per valutare la tua candidatura e proporti a famiglie che cercano assistenza.",
  "Li vedono i nostri operatori. Alla famiglia a cui ti proponiamo comunichiamo solo il tuo nome e la tua disponibilità.",
  "Per confrontare il tuo profilo con le richieste usiamo anche un servizio di intelligenza artificiale, che non riceve nome, cognome, indirizzo, email o telefono. La scelta finale è sempre di una persona.",
  "Se la candidatura non viene accettata, cancelliamo i dati dopo 6 mesi. Puoi chiederci in ogni momento di vederli, correggerli o cancellarli.",
] as const;

const SELECT_CLASSES =
  "h-12 w-full rounded-lg border border-input bg-background px-3 py-2 text-base text-foreground transition-colors outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 aria-invalid:border-destructive aria-invalid:ring-3 aria-invalid:ring-destructive/20";

interface CaregiverFieldsInput {
  state: CaregiverFormState;
  setState: Dispatch<SetStateAction<CaregiverFormState>>;
  errors: ValidationErrors;
  setErrors: Dispatch<SetStateAction<ValidationErrors>>;
}

export type CaregiverFields = ReturnType<typeof useCaregiverFields>;

export function useCaregiverFields({ state, setState, errors, setErrors }: CaregiverFieldsInput) {
  const [cookingInput, setCookingInput] = useState("");
  const [cookingInputError, setCookingInputError] = useState<string | null>(null);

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
        return patch.type ? withSuggestedAvailability(next) : next;
      }),
    }));
    clearErrorsWithPrefix(`availabilities.${index}`);
    clearFieldError("availabilities");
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

  /** Adds the typed style. Returns all the styles, or null when it is not valid. */
  function addTypedCookingStyle(): string[] | null {
    const trimmed = cookingInput.trim();
    if (!trimmed) return state.cooking_styles;
    if (hasNul(cookingInput)) {
      setCookingInputError("Contiene caratteri non validi.");
      return null;
    }
    if (trimmed.length > MAX_COOKING_STYLE_LENGTH) {
      setCookingInputError(
        `Ogni stile di cucina può contenere al massimo ${MAX_COOKING_STYLE_LENGTH} caratteri.`,
      );
      return null;
    }
    const alreadyPresent = state.cooking_styles.some(
      (item) => item.toLowerCase() === trimmed.toLowerCase(),
    );
    const styles = alreadyPresent ? state.cooking_styles : [...state.cooking_styles, trimmed];
    setState((prev) => ({ ...prev, cooking_styles: styles }));
    setCookingInput("");
    setCookingInputError(null);
    clearFieldError("cooking_styles");
    return styles;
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

  return {
    state,
    setState,
    errors,
    clearFieldError,
    cookingInput,
    setCookingInput,
    cookingInputError,
    setCookingInputError,
    skillsError,
    skillsLoading,
    refetchSkills,
    skillMap,
    activitySkills,
    conditionSkills,
    updateLanguage,
    addLanguage,
    removeLanguage,
    toggleSkill,
    updateSkillYears,
    addQualification,
    updateQualification,
    removeQualification,
    addAvailability,
    updateAvailability,
    removeAvailability,
    toggleSuggestedCookingStyle,
    addTypedCookingStyle,
    removeCookingStyle,
    toggleDiet,
  };
}

interface CaregiverStepFieldsProps {
  step: StepNumber;
  fields: CaregiverFields;
  /** Texts that make sense only while applying: privacy consent, "press Avanti". */
  showApplicationNotes?: boolean;
}

export function CaregiverStepFields({
  step,
  fields,
  showApplicationNotes = true,
}: CaregiverStepFieldsProps) {
  const { locale, t, label, message } = useTranslator();
  const {
    state,
    setState,
    errors,
    clearFieldError,
    cookingInput,
    setCookingInput,
    cookingInputError,
    setCookingInputError,
    skillsError,
    skillsLoading,
    refetchSkills,
    activitySkills,
    conditionSkills,
    updateLanguage,
    addLanguage,
    removeLanguage,
    toggleSkill,
    updateSkillYears,
    addQualification,
    updateQualification,
    removeQualification,
    addAvailability,
    updateAvailability,
    removeAvailability,
    toggleSuggestedCookingStyle,
    addTypedCookingStyle,
    removeCookingStyle,
    toggleDiet,
  } = fields;

  return (
    <>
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
                    {t("Indirizzo di casa")} <span aria-hidden="true">*</span>
                  </Label>
                  <p id="address-hint" className="text-base text-muted-foreground">
                    {t(
                      "Scrivi la via e il comune, poi scegli l'indirizzo dall'elenco. Serve a proporti famiglie vicine: lo vedono solo i nostri operatori.",
                    )}
                  </p>
                  {errors.municipality_code && (
                    <p id="address-error" className="text-base font-medium text-destructive">
                      {message(errors.municipality_code)}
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
              positionHint={t("Solo se adesso sei a casa tua.")}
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
              {t("Raggio massimo di spostamento (km)")} <span aria-hidden="true">*</span>
            </Label>
            <p id="max_distance_km-hint" className="text-base text-muted-foreground">
              {t("Indica fino a quanti chilometri da casa puoi spostarti (da 0 a {max} km).", {
                max: MAX_DISTANCE_KM,
              })}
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
              <p id="max_distance_km-error" className="text-base font-medium text-destructive">
                {message(errors.max_distance_km)}
              </p>
            )}
          </div>

          <fieldset className="flex flex-col gap-3">
            <legend className="text-base font-medium">{t("Patente e auto")}</legend>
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
              <span>{t("Ho la patente di guida")}</span>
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
              <span>{t("Ho un'auto propria")}</span>
            </label>
          </fieldset>
        </div>
      )}

      {/* STEP 3: Lingue */}
      {step === 3 && (
        <div className="flex flex-col gap-5">
          {errors.languages && (
            <p className="text-base font-medium text-destructive">{message(errors.languages)}</p>
          )}

          {state.languages.map((item, idx) => {
            const langErr = errors[`languages.${idx}.language`];
            const levelErr = errors[`languages.${idx}.level`];
            return (
              <fieldset
                key={item.id}
                className="flex flex-col gap-4 rounded-xl border border-border p-4"
              >
                <legend className="px-1 text-base font-bold">
                  {t("Lingua {n}", { n: idx + 1 })}
                </legend>
                {state.languages.length > 1 && (
                  <div className="flex justify-end">
                    <Button
                      type="button"
                      variant="destructive"
                      size="lg"
                      onClick={() => removeLanguage(idx)}
                      aria-label={t("Rimuovi lingua {n}", { n: idx + 1 })}
                      className="min-h-11 gap-1.5 text-base"
                    >
                      <Trash2 className="size-4" aria-hidden="true" />
                      {t("Rimuovi")}
                    </Button>
                  </div>
                )}

                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor={`lang-${idx}-language`} className="text-base font-medium">
                      {t("Lingua")} <span aria-hidden="true">*</span>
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
                      <option value="">{t("Seleziona una lingua...")}</option>
                      {languageOptions(locale).map((opt) => (
                        <option key={opt.code} value={opt.code}>
                          {" "}
                          {opt.label}{" "}
                        </option>
                      ))}
                    </select>
                    {langErr && (
                      <p
                        id={`lang-${idx}-language-error`}
                        className="text-base font-medium text-destructive"
                      >
                        {message(langErr)}
                      </p>
                    )}
                  </div>

                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor={`lang-${idx}-level`} className="text-base font-medium">
                      {t("Livello")} <span aria-hidden="true">*</span>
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
                      <option value="">{t("Seleziona il livello...")}</option>
                      {LANGUAGE_LEVEL_OPTIONS.map((opt) => (
                        <option key={opt.value} value={opt.value}>
                          {" "}
                          {label(opt.label)}
                        </option>
                      ))}
                    </select>
                    {levelErr && (
                      <p
                        id={`lang-${idx}-level-error`}
                        className="text-base font-medium text-destructive"
                      >
                        {message(levelErr)}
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
            {t("Aggiungi un'altra lingua")}
          </Button>
        </div>
      )}

      {/* STEP 4: Competenze */}
      {step === 4 && (
        <div className="flex flex-col gap-6">
          {skillsLoading && (
            <div className="flex items-center gap-2 text-base text-muted-foreground">
              <Loader2 className="size-5 animate-spin" aria-hidden="true" />
              <span>{t("Caricamento elenco competenze...")}</span>
            </div>
          )}

          {skillsError && (
            <div
              role="alert"
              className="flex flex-col gap-3 rounded-lg border border-destructive/40 bg-destructive/10 p-4 text-base text-destructive"
            >
              <p>{message(extractProblemMessage(skillsError, skillsError.status))}</p>
              <Button
                type="button"
                variant="outline"
                size="lg"
                onClick={refetchSkills}
                className="h-auto min-h-11 w-fit max-w-full py-1 text-base whitespace-normal"
              >
                {t("Riprova a caricare le competenze")}
              </Button>
            </div>
          )}

          {!skillsLoading && !skillsError && (
            <>
              {[
                {
                  legend: t("Attività di assistenza"),
                  items: activitySkills,
                },
                {
                  legend: t("Condizioni ed esperienze specifiche"),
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
                                checked ? "border-brand bg-brand/5" : "border-border bg-background"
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
                                <span>{label(skill.label_it)}</span>
                              </label>
                              {checked && (
                                <div className="mt-3 flex flex-col gap-1.5 pl-8">
                                  <Label
                                    htmlFor={`skill-${skill.code}-years`}
                                    className="text-base font-medium"
                                  >
                                    {t("Anni di esperienza")} — {label(skill.label_it)}{" "}
                                    <span aria-hidden="true">*</span>
                                  </Label>
                                  <Input
                                    id={`skill-${skill.code}-years`}
                                    name={`skills.${skill.code}.years_experience`}
                                    type="text"
                                    inputMode="numeric"
                                    required
                                    value={draft?.years_experience ?? "1"}
                                    onChange={(e) => updateSkillYears(skill.code, e.target.value)}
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
                                      className="text-base font-medium text-destructive"
                                    >
                                      {message(yearsErr)}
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
            <p className="text-base font-medium text-destructive">
              {message(errors.qualifications)}
            </p>
          )}

          {state.qualifications.length === 0 && showApplicationNotes ? (
            <p className="rounded-xl border border-dashed border-border bg-muted/30 p-4 text-base text-muted-foreground">
              {t(
                "Questo passaggio è facoltativo, ma per essere proposta alle famiglie ti servirà almeno un attestato regionale, una qualifica OSS o UNI 11766, che controlleremo insieme. Se hai attestati regionali, qualifica OSS, corsi di primo soccorso o iscrizioni a registri, aggiungili qui; altrimenti puoi proseguire cliccando su Avanti.",
              )}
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
                  <legend className="px-1 text-base font-bold">
                    {t("Qualifica {n}", { n: idx + 1 })}
                  </legend>
                  <div className="flex justify-end">
                    <Button
                      type="button"
                      variant="destructive"
                      size="lg"
                      onClick={() => removeQualification(idx)}
                      aria-label={t("Rimuovi qualifica {n}", { n: idx + 1 })}
                      className="min-h-11 gap-1.5 text-base"
                    >
                      <Trash2 className="size-4" aria-hidden="true" />
                      {t("Rimuovi")}
                    </Button>
                  </div>

                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor={`qual-${idx}-type`} className="text-base font-medium">
                      {t("Tipo di qualifica")} <span aria-hidden="true">*</span>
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
                      <option value="">{t("Seleziona il tipo...")}</option>
                      {QUALIFICATION_TYPE_OPTIONS.map((opt) => (
                        <option key={opt.value} value={opt.value}>
                          {" "}
                          {label(opt.label)}
                        </option>
                      ))}
                    </select>
                    {typeErr && (
                      <p
                        id={`qual-${idx}-type-error`}
                        className="text-base font-medium text-destructive"
                      >
                        {message(typeErr)}
                      </p>
                    )}
                  </div>

                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor={`qual-${idx}-issuer`} className="text-base font-medium">
                      {t("Ente di rilascio")} <span aria-hidden="true">*</span>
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
                      placeholder={t("Es. Regione Emilia-Romagna, Croce Rossa...")}
                      className="h-12 text-base"
                    />
                    {issuerErr && (
                      <p
                        id={`qual-${idx}-issuer-error`}
                        className="text-base font-medium text-destructive"
                      >
                        {message(issuerErr)}
                      </p>
                    )}
                  </div>

                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor={`qual-${idx}-title`} className="text-base font-medium">
                      {t("Titolo o denominazione (facoltativo)")}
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
                        className="text-base font-medium text-destructive"
                      >
                        {message(titleErr)}
                      </p>
                    )}
                  </div>

                  <div className="grid gap-4 sm:grid-cols-2">
                    <div className="flex flex-col gap-1.5">
                      <Label htmlFor={`qual-${idx}-issued_on`} className="text-base font-medium">
                        {t("Data di rilascio")} <span aria-hidden="true">*</span>
                      </Label>
                      <Input
                        id={`qual-${idx}-issued_on`}
                        name={`qualifications.${idx}.issued_on`}
                        type="date"
                        required
                        value={item.issued_on}
                        onChange={(e) => updateQualification(idx, { issued_on: e.target.value })}
                        aria-invalid={issuedErr ? "true" : "false"}
                        aria-describedby={issuedErr ? `qual-${idx}-issued_on-error` : undefined}
                        className="h-12 text-base"
                      />
                      {issuedErr && (
                        <p
                          id={`qual-${idx}-issued_on-error`}
                          className="text-base font-medium text-destructive"
                        >
                          {message(issuedErr)}
                        </p>
                      )}
                    </div>

                    <div className="flex flex-col gap-1.5">
                      <Label htmlFor={`qual-${idx}-expires_on`} className="text-base font-medium">
                        {t("Data di scadenza (facoltativa)")}
                      </Label>
                      <Input
                        id={`qual-${idx}-expires_on`}
                        name={`qualifications.${idx}.expires_on`}
                        type="date"
                        value={item.expires_on}
                        onChange={(e) => updateQualification(idx, { expires_on: e.target.value })}
                        aria-invalid={expiresErr ? "true" : "false"}
                        aria-describedby={expiresErr ? `qual-${idx}-expires_on-error` : undefined}
                        className="h-12 text-base"
                      />
                      {expiresErr && (
                        <p
                          id={`qual-${idx}-expires_on-error`}
                          className="text-base font-medium text-destructive"
                        >
                          {message(expiresErr)}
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
            {t("Aggiungi una qualifica")}
          </Button>
        </div>
      )}

      {/* STEP 6: Disponibilità */}
      {step === 6 && (
        <AvailabilityStep
          availabilities={state.availabilities}
          errors={errors}
          onChange={updateAvailability}
          onAdd={addAvailability}
          onRemove={removeAvailability}
        />
      )}

      {/* STEP 7: Abitudini, presentazione e privacy */}
      {step === 7 && (
        <div className="flex flex-col gap-6">
          <fieldset className="flex flex-col gap-3">
            <legend className="text-base font-medium">{t("Abitudini in casa")}</legend>
            <label
              htmlFor="ok_with_pets"
              className="flex min-h-12 cursor-pointer items-center gap-3 rounded-lg border border-input px-4 py-2.5 text-base has-[:checked]:border-brand has-[:checked]:bg-brand/10"
            >
              <input
                id="ok_with_pets"
                name="ok_with_pets"
                type="checkbox"
                checked={state.ok_with_pets}
                onChange={(e) => setState((prev) => ({ ...prev, ok_with_pets: e.target.checked }))}
                className="size-5 accent-brand"
              />
              <span>{t("Sono disponibile a lavorare in case con animali domestici")}</span>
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
              <span>{t("Fumo")}</span>
            </label>
          </fieldset>

          <div className="flex flex-col gap-2.5">
            <Label htmlFor="cooking-style-input" className="text-base font-medium">
              {t("Stili di cucina che sai preparare (facoltativo)")}
            </Label>
            <p id="cooking-style-hint" className="text-base text-muted-foreground">
              {t(
                "Seleziona tra le proposte oppure aggiungi altri stili (massimo {max} caratteri ciascuno).",
                { max: MAX_COOKING_STYLE_LENGTH },
              )}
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
                    size="lg"
                    aria-pressed={active}
                    onClick={() => toggleSuggestedCookingStyle(style)}
                    className="min-h-10 text-base"
                  >
                    {" "}
                    {label(style)}{" "}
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
                    addTypedCookingStyle();
                  }
                }}
                aria-invalid={cookingInputError || errors.cooking_styles ? "true" : "false"}
                aria-describedby={
                  cookingInputError || errors.cooking_styles
                    ? "cooking-style-hint cooking-style-error"
                    : "cooking-style-hint"
                }
                placeholder={t("Es. cucina siciliana, cucina leggera...")}
                className="h-12 text-base"
              />
              <Button
                type="button"
                variant="outline"
                onClick={addTypedCookingStyle}
                className="min-h-12 shrink-0 px-4 text-base"
              >
                {t("Aggiungi")}
              </Button>
            </div>

            {(cookingInputError || errors.cooking_styles) && (
              <p id="cooking-style-error" className="text-base font-medium text-destructive">
                {message(cookingInputError ?? errors.cooking_styles)}
              </p>
            )}

            {state.cooking_styles.length > 0 && (
              <ul
                aria-label={t("Stili di cucina selezionati")}
                className="flex flex-wrap gap-2 pt-1"
              >
                {state.cooking_styles.map((style) => (
                  <li
                    key={style}
                    className="inline-flex items-center gap-1.5 rounded-full border border-brand/40 bg-brand/10 px-3 py-1 text-base font-medium text-foreground"
                  >
                    <span>{label(style)}</span>
                    <button
                      type="button"
                      onClick={() => removeCookingStyle(style)}
                      aria-label={t("Rimuovi stile di cucina {style}", { style: label(style) })}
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
              {t("Diete che sai preparare (facoltativo)")}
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
                  <span>{label(opt.label)}</span>
                </label>
              ))}
            </div>
          </fieldset>

          <div className="flex flex-col gap-1.5">
            <Label htmlFor="bio" className="text-base font-medium">
              {t("Presentazione libera (facoltativa)")}
            </Label>
            <p id="bio-hint" className="text-base text-muted-foreground">
              {t(
                "Racconta il tuo stile di lavoro, le esperienze più significative e le attività che svolgi volentieri (massimo {max} caratteri).",
                { max: MAX_BIO_LENGTH },
              )}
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
            <div className="flex items-center justify-between gap-2 text-base text-muted-foreground">
              <span>
                {t("{count} / {max} caratteri", { count: state.bio.length, max: MAX_BIO_LENGTH })}
              </span>
            </div>
            {errors.bio && (
              <p id="bio-error" className="text-base font-medium text-destructive">
                {message(errors.bio)}
              </p>
            )}
          </div>

          {showApplicationNotes && (
            <div className="flex flex-col gap-3 rounded-xl border border-border bg-muted/30 p-4">
              <h3 className="text-base font-bold">{t("Informativa sulla privacy")}</h3>
              {locale !== "it" && (
                <div className="flex flex-col gap-2 rounded-lg border border-amber-300 bg-amber-50 p-3 text-base text-amber-950">
                  {" "}
                  <p>
                    {t(
                      "Questa traduzione aspetta il controllo di un madrelingua e di un legale: vale il testo italiano.",
                    )}
                  </p>{" "}
                  <details lang="it">
                    {" "}
                    <summary className="min-h-8 cursor-pointer font-bold underline">
                      Leggi il testo italiano
                    </summary>{" "}
                    <ul className="mt-2 list-disc space-y-1.5 pl-5">
                      {PRIVACY_TEXTS.map((text) => (
                        <li key={text}>{text}</li>
                      ))}
                    </ul>{" "}
                  </details>{" "}
                </div>
              )}{" "}
              <ul
                id="privacy-notice"
                className="list-disc space-y-1.5 pl-5 text-base text-foreground"
              >
                {PRIVACY_TEXTS.map((text) => (
                  <li key={text}>{t(text)}</li>
                ))}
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
                  {t(
                    "Ho letto e accetto l'informativa sulla privacy per il trattamento dei miei dati personali ai fini della candidatura.",
                  )}{" "}
                  <span aria-hidden="true">*</span>
                </span>
              </label>
              {errors.privacy_accepted && (
                <p
                  id="privacy_accepted-error"
                  className="pl-8 text-base font-medium text-destructive"
                >
                  {message(errors.privacy_accepted)}
                </p>
              )}
            </div>
          )}
        </div>
      )}
    </>
  );
}

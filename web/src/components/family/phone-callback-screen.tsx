"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Phone } from "lucide-react";

import { FormActions } from "@/components/form/form-actions";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, toApiError, unwrapVoid } from "@/lib/api/client";

import { MAX_NAME_LENGTH, normalizePhone, validatePhoneCallback } from "./validation";

interface PhoneCallbackScreenProps {
  initialFirstName: string;
  initialPhone: string;
  /** Name and phone reached us: an operator will call. */
  onSent: (firstName: string, phone: string) => void;
  onClose: () => void;
}

export function PhoneCallbackScreen({
  initialFirstName,
  initialPhone,
  onSent,
  onClose,
}: PhoneCallbackScreenProps) {
  const [firstName, setFirstName] = useState(initialFirstName);
  const [phone, setPhone] = useState(initialPhone);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState("");
  const [sent, setSent] = useState(false);

  const headingRef = useRef<HTMLHeadingElement>(null);
  const firstNameRef = useRef<HTMLInputElement>(null);
  const phoneRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    headingRef.current?.focus();
  }, [sent]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (sending) return;
    const validationErrors = validatePhoneCallback(firstName, phone);
    setErrors(validationErrors);

    if (validationErrors.requesterFirstName) {
      firstNameRef.current?.focus();
      return;
    }
    if (validationErrors.requesterPhone) {
      phoneRef.current?.focus();
      return;
    }

    setSending(true);
    setSendError("");
    const body = { first_name: firstName.trim(), phone: normalizePhone(phone) };
    try {
      unwrapVoid(await api.POST("/family/callbacks", { body }));
      setSent(true);
      onSent(body.first_name, body.phone);
    } catch (err: unknown) {
      setSendError(toApiError(err).message);
    } finally {
      setSending(false);
    }
  }

  if (sent) {
    return (
      <div className="flex flex-1 flex-col gap-5">
        <h2
          ref={headingRef}
          tabIndex={-1}
          className="text-2xl leading-tight font-extrabold text-foreground outline-none"
        >
          Ti chiamiamo noi
        </h2>
        <p className="text-lg">
          Un operatore chiamerà {firstName.trim()} al numero{" "}
          <strong className="whitespace-nowrap">{normalizePhone(phone)}</strong>. Non devi fare
          altro.
        </p>
        <p className="text-lg">
          Se vuoi, intanto puoi rispondere alle domande: al telefono faremo prima.
        </p>
        <div className="flex flex-col gap-3 sm:flex-row">
          <Button asChild className="min-h-14 px-6 text-lg font-bold">
            <Link href="/">Ho finito</Link>
          </Button>
          <Button
            type="button"
            variant="outline"
            onClick={onClose}
            className="min-h-14 px-6 text-lg font-bold"
          >
            Rispondi alle domande
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="flex flex-1 flex-col gap-5">
      <form onSubmit={handleSubmit} noValidate className="flex flex-1 flex-col gap-5">
        <fieldset className="m-0 flex flex-col gap-5 border-0 p-0">
          <legend className="mb-2 w-full">
            <h2
              ref={headingRef}
              tabIndex={-1}
              className="text-2xl leading-tight font-extrabold text-foreground outline-none"
            >
              Preferisci una telefonata?
            </h2>
            <p className="mt-2 text-lg">
              Lasciaci nome e numero: ti chiama un operatore, senza rispondere alle domande.
            </p>
          </legend>

          <div className="flex flex-col gap-2">
            <Label htmlFor="callback-first-name" className="text-lg font-bold text-foreground">
              Il tuo nome <span aria-hidden="true">*</span>
            </Label>
            <Input
              ref={firstNameRef}
              id="callback-first-name"
              name="requester_first_name"
              type="text"
              autoComplete="given-name"
              enterKeyHint="next"
              maxLength={MAX_NAME_LENGTH}
              required
              value={firstName}
              onChange={(e) => {
                setFirstName(e.target.value);
                if (errors.requesterFirstName) {
                  setErrors((prev) => {
                    const next = { ...prev };
                    delete next.requesterFirstName;
                    return next;
                  });
                }
              }}
              aria-invalid={errors.requesterFirstName ? "true" : "false"}
              aria-describedby={errors.requesterFirstName ? "callback-first-name-error" : undefined}
              placeholder="Es. Maria"
              className="min-h-14 px-4 text-lg"
            />
            {errors.requesterFirstName && (
              <p
                id="callback-first-name-error"
                role="alert"
                className="text-base font-medium text-destructive"
              >
                {errors.requesterFirstName}
              </p>
            )}
          </div>

          <div className="flex flex-col gap-2">
            <Label htmlFor="callback-phone" className="text-lg font-bold text-foreground">
              Il tuo numero di telefono <span aria-hidden="true">*</span>
            </Label>
            <p id="callback-phone-hint" className="text-base text-muted-foreground">
              Inserisci cifre e spazi (puoi includere +39).
            </p>
            <Input
              ref={phoneRef}
              id="callback-phone"
              name="requester_phone"
              type="tel"
              inputMode="tel"
              autoComplete="tel"
              enterKeyHint="done"
              maxLength={20}
              required
              value={phone}
              onChange={(e) => {
                setPhone(e.target.value);
                if (errors.requesterPhone) {
                  setErrors((prev) => {
                    const next = { ...prev };
                    delete next.requesterPhone;
                    return next;
                  });
                }
              }}
              aria-invalid={errors.requesterPhone ? "true" : "false"}
              aria-describedby={
                errors.requesterPhone
                  ? "callback-phone-hint callback-phone-error"
                  : "callback-phone-hint"
              }
              placeholder="Es. +39 000 1234567"
              className="min-h-14 px-4 text-lg"
            />
            {errors.requesterPhone && (
              <p
                id="callback-phone-error"
                role="alert"
                className="text-base font-medium text-destructive"
              >
                {errors.requesterPhone}
              </p>
            )}
          </div>
        </fieldset>

        <p className="text-base text-muted-foreground">
          Usiamo nome e numero solo per richiamarti. Li cancelliamo dopo la telefonata, o dopo 30
          giorni se non riusciamo a parlarti.
        </p>

        {sendError && (
          <p role="alert" className="text-lg font-bold text-destructive">
            {sendError}
          </p>
        )}

        <FormActions
          submitLabel={sending ? "Invio…" : "Chiamatemi"}
          submitIcon={<Phone className="size-5" aria-hidden="true" />}
          onBack={onClose}
          disabled={sending}
        />
      </form>
    </div>
  );
}

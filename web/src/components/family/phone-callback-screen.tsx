"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { ArrowLeft, Info, PhoneCall } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

import { MAX_NAME_LENGTH, normalizePhone, validatePhoneCallback } from "./validation";

interface PhoneCallbackScreenProps {
  initialFirstName: string;
  initialPhone: string;
  onSave: (firstName: string, phone: string) => void;
  onCancel: () => void;
}

export function PhoneCallbackScreen({
  initialFirstName,
  initialPhone,
  onSave,
  onCancel,
}: PhoneCallbackScreenProps) {
  const [firstName, setFirstName] = useState(initialFirstName);
  const [phone, setPhone] = useState(initialPhone);
  const [errors, setErrors] = useState<Record<string, string>>({});

  const headingRef = useRef<HTMLHeadingElement>(null);
  const firstNameRef = useRef<HTMLInputElement>(null);
  const phoneRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    headingRef.current?.focus();
  }, []);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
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

    onSave(firstName.trim(), normalizePhone(phone));
  }

  return (
    <div className="flex flex-col gap-6">
      <div
        role="note"
        aria-label="Avviso importante"
        className="flex items-start gap-3 rounded-xl border-2 border-amber-700/40 bg-amber-50 p-4 text-foreground"
      >
        <Info className="mt-0.5 size-6 shrink-0 text-amber-800" aria-hidden="true" />
        <div className="flex flex-col gap-1">
          <p className="text-lg font-bold text-foreground">
            La richiesta non è ancora stata inviata.
          </p>
          <p className="text-base leading-relaxed text-foreground">
            Qui puoi salvare il tuo nome e il tuo numero di telefono per segnalare che preferisci
            essere richiamato da un operatore. Dopo aver salvato, servono ancora le altre risposte
            per poter inviare la richiesta.
          </p>
        </div>
      </div>

      <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-6">
        <fieldset className="m-0 flex flex-col gap-5 border-0 p-0">
          <legend className="mb-2 w-full">
            <h2
              ref={headingRef}
              tabIndex={-1}
              className="flex items-center gap-2.5 text-2xl font-bold leading-snug text-foreground outline-none"
            >
              <PhoneCall className="size-7 shrink-0 text-brand" aria-hidden="true" />
              <span>Preferisco essere chiamato al telefono</span>
            </h2>
          </legend>

          <p className="text-base text-muted-foreground">
            Lascia il tuo nome e un numero su cui l&apos;operatore potrà richiamarti dopo
            l&apos;invio completo della richiesta.
          </p>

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

        <div className="flex flex-col gap-3 pt-2 sm:flex-row-reverse sm:justify-between">
          <Button type="submit" className="min-h-14 px-6 text-lg font-bold">
            Salva e prosegui con le domande
          </Button>
          <Button
            type="button"
            variant="outline"
            onClick={onCancel}
            className="min-h-14 px-6 text-lg font-bold"
          >
            <ArrowLeft className="size-5" aria-hidden="true" />
            Torna indietro
          </Button>
        </div>
      </form>
    </div>
  );
}

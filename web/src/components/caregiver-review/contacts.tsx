"use client";

import { useState, type FormEvent } from "react";

import type { Place } from "@/components/address/address";
import { addressPayload } from "@/components/address/address";
import { AddressPicker } from "@/components/address/address-picker";
import { MAX_DISTANCE_KM } from "@/components/caregiver/form-state";
import { MunicipalityCombobox } from "@/components/caregiver/municipality-combobox";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, toApiError, unwrap } from "@/lib/api/client";

import type { Caregiver } from "./labels";

interface ContactsEditorProps {
  profile: Caregiver;
  onSaved: (profile: Caregiver) => void;
}

/** Contacts, address and distance: what an operator changes on the phone with a caregiver. */
export function ContactsEditor({ profile, onSaved }: ContactsEditorProps) {
  const [open, setOpen] = useState(false);
  if (!open) {
    return (
      <Button variant="outline" size="lg" onClick={() => setOpen(true)}>
        Modifica contatti e raggio
      </Button>
    );
  }
  return (
    <ContactsForm
      profile={profile}
      onCancel={() => setOpen(false)}
      onSaved={(saved) => {
        setOpen(false);
        onSaved(saved);
      }}
    />
  );
}

function ContactsForm({
  profile,
  onSaved,
  onCancel,
}: ContactsEditorProps & { onCancel: () => void }) {
  const [email, setEmail] = useState(profile.email);
  const [phone, setPhone] = useState(profile.phone);
  const [distance, setDistance] = useState(String(profile.max_distance_km));
  /** Null keeps the saved address. */
  const [place, setPlace] = useState<Place | null>(null);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (saving) return;
    const km = Number(distance);
    if (!/^\d+$/.test(distance.trim()) || km > MAX_DISTANCE_KM) {
      setError(`Il raggio va da 0 a ${MAX_DISTANCE_KM} km.`);
      return;
    }
    if (place && !place.municipality) {
      setError("Scegli il nuovo indirizzo dall'elenco, oppure tieni quello di prima.");
      return;
    }
    setSaving(true);
    setError("");
    try {
      onSaved(
        unwrap(
          await api.PUT("/caregivers/{caregiver_id}/contacts", {
            params: { path: { caregiver_id: profile.id } },
            body: {
              email: email.trim(),
              phone: phone.trim(),
              municipality_code: place?.municipality?.istat_code ?? profile.municipality_code,
              address: place ? addressPayload(place.address) : profile.address,
              max_distance_km: km,
            },
          }),
        ),
      );
    } catch (err: unknown) {
      setError(toApiError(err).message);
      setSaving(false);
    }
  }

  return (
    <form
      onSubmit={submit}
      noValidate
      aria-label="Contatti e raggio"
      className="space-y-4 rounded-lg border p-4"
    >
      <div className="space-y-1">
        <Label htmlFor="contact-email">Email</Label>
        <Input
          id="contact-email"
          type="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          aria-describedby="contact-email-hint"
        />
        <p id="contact-email-hint" className="text-sm text-muted-foreground">
          È anche l&apos;email con cui la badante accede.
        </p>
      </div>
      <div className="space-y-1">
        <Label htmlFor="contact-phone">Telefono</Label>
        <Input
          id="contact-phone"
          type="tel"
          value={phone}
          onChange={(event) => setPhone(event.target.value)}
        />
      </div>
      <div className="space-y-1">
        <Label htmlFor="contact-distance">Raggio (km)</Label>
        <Input
          id="contact-distance"
          inputMode="numeric"
          value={distance}
          onChange={(event) => setDistance(event.target.value)}
          className="max-w-28"
        />
      </div>
      {place ? (
        <div className="space-y-2">
          <AddressPicker
            inputId="contact-address"
            hintId="contact-address-hint"
            heading={
              <div className="space-y-1">
                <Label htmlFor="contact-address">Nuovo indirizzo</Label>
                <p id="contact-address-hint" className="text-sm text-muted-foreground">
                  Scrivi la via e il comune, poi scegli dall&apos;elenco.
                </p>
              </div>
            }
            value={place}
            onChange={setPlace}
            positionHint="Solo se sei a casa della badante."
            municipalityField={
              <MunicipalityCombobox
                id="contact-address"
                selected={place.municipality}
                onSelect={(municipality) => setPlace({ municipality, address: null })}
              />
            }
          />
          <Button type="button" variant="outline" size="lg" onClick={() => setPlace(null)}>
            Tieni l&apos;indirizzo di prima
          </Button>
        </div>
      ) : (
        <Button
          type="button"
          variant="outline"
          size="lg"
          onClick={() => setPlace({ municipality: null, address: null })}
        >
          Cambia indirizzo
        </Button>
      )}
      {error && (
        <p role="alert" className="font-medium text-destructive">
          {error}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" size="lg" disabled={saving}>
          {saving ? "Salvataggio…" : "Salva contatti"}
        </Button>
        <Button type="button" variant="outline" size="lg" disabled={saving} onClick={onCancel}>
          Annulla
        </Button>
      </div>
    </form>
  );
}

interface SkillsCheckProps {
  profile: Caregiver;
  onChecked: () => void;
}

/** Shown while the caregiver's own changes to her skills wait for an operator. */
export function SkillsCheck({ profile, onChecked }: SkillsCheckProps) {
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  async function confirm() {
    setSaving(true);
    setError("");
    try {
      unwrap(
        await api.POST("/caregivers/{caregiver_id}/skills-check", {
          params: { path: { caregiver_id: profile.id } },
        }),
      );
      onChecked();
    } catch (err: unknown) {
      setError(toApiError(err).message);
      setSaving(false);
    }
  }

  return (
    <div className="space-y-2 rounded-lg border border-amber-300 bg-amber-50 p-3 text-amber-950">
      <p>La badante ha cambiato le competenze dopo l&apos;approvazione. Controllale con lei.</p>
      <Button size="lg" disabled={saving} onClick={() => void confirm()}>
        {saving ? "Conferma…" : "Ho controllato le competenze"}
      </Button>
      {error && (
        <p role="alert" className="font-medium text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}
